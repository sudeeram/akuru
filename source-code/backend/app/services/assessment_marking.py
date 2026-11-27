import hashlib
import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.base import AIProviderError, AIRequest, AIResult
from app.ai.prompts import get_prompt
from app.ai.router import AIAccountRouter
from app.config import Settings
from app.errors import DomainError
from app.models import (AIInvocation, Assessment, AssessmentAnswer, AssessmentQuestion, AssessmentResult, AssessmentWorkingFile,
    Document, DocumentBlock, DocumentPage, RetrievalChunk, Textbook, TextbookGroup, TextbookTopic,
    TextbookTopicContentVersion, User)
from app.schemas.assessments import AssessmentPassOne, AssessmentPassTwo
from app.services import subject_marking, marking_rules
from app.services import evaluations, mastery, student_coins, usage_limits, weaknesses


SCHEMA_VERSION = "assessment-result-v1"


def _official_points(question: AssessmentQuestion) -> list[dict]:
    points = []
    for index, raw in enumerate(question.rubric.get("markingPoints", []), 1):
        value = raw if isinstance(raw, dict) else {"text": str(raw)}
        criterion = str(value.get("text") or value.get("criterion") or "").strip()
        if not criterion:
            continue
        marks = int(value.get("marks") or value.get("maxMarks") or 1)
        points.append({"pointId": str(value.get("code") or value.get("markCode") or f"P{index}"),
                       "criterion": criterion, "maxMarks": marks, "dependsOn": value.get("dependsOn"),
                       "followThrough": value.get("followThrough", False), "acceptedAnswers": value.get("acceptedAnswers", [])})
    if not points:
        raise DomainError("assessment_rubric_required", "This question has no approved marking points and cannot be assessed automatically.", 409)
    if question.rubric.get("scoringRules") is not None:
        marking_rules.validate_rules(points, question.marks, question.rubric["scoringRules"])
    elif sum(point["maxMarks"] for point in points) > question.marks:
        raise DomainError("assessment_rubric_invalid", "The approved marking points exceed the question maximum.", 409)
    return points


def _sources(db: Session, question: AssessmentQuestion, limit: int) -> list[dict]:
    manifest = [{"type": "frozen_question", "questionVersionId": str(question.source_question_version_id) if question.source_question_version_id else None,
                 "tutorPaperReleaseId": str(question.tutor_paper_release_id) if question.tutor_paper_release_id else None,
                 "documentVersionId": str(question.source_document_version_id), "locations": question.source_locations},
                {"type": "frozen_rubric", "rubric": question.rubric}]
    topic_ids = [uuid.UUID(value) for value in (question.topic_ids or [])]
    if topic_ids:
        rows = db.execute(select(RetrievalChunk, Document, TextbookTopic, TextbookGroup, Textbook).join(
            Document, Document.id == RetrievalChunk.document_id).join(TextbookTopic, TextbookTopic.id == RetrievalChunk.topic_id
            ).join(TextbookGroup, TextbookGroup.id == RetrievalChunk.group_id).join(
            Textbook, Textbook.id == TextbookTopic.textbook_id).join(
            TextbookTopicContentVersion, TextbookTopicContentVersion.id == RetrievalChunk.topic_content_version_id).where(
            RetrievalChunk.status == "active", RetrievalChunk.topic_id.in_(topic_ids),
            RetrievalChunk.source_type == "textbook_section", Document.review_state == "published",
            Document.removed_at.is_(None), Textbook.status == "published", TextbookTopic.status == "published",
            TextbookTopicContentVersion.topic_id == TextbookTopic.id,
            TextbookTopicContentVersion.status == "published",
        ).order_by(RetrievalChunk.topic_id, RetrievalChunk.page_number, RetrievalChunk.source_ordinal).limit(limit)).all()
        for chunk, document, topic, group, book in rows:
            block = db.get(DocumentBlock, chunk.source_item_id)
            page = db.get(DocumentPage, block.page_id) if block else None
            manifest.append({"type": "textbook_context", "chunkId": str(chunk.id), "documentId": str(document.id),
                "documentVersionId": str(chunk.document_version_id), "documentTitle": document.title,
                "topicRef": topic.public_ref, "topicCode": topic.code, "topicTitle": topic.title,
                "groupLabel": book.group_label, "groupCode": group.code, "groupTitle": group.title,
                "page": chunk.page_number, "printedPage": page.printed_page_label if page else None,
                "boundingBox": chunk.bounding_box, "contentHash": chunk.content_hash, "content": chunk.content})
        if not rows:
            manifest.append({"type": "evidence_insufficient", "reason": "No reviewed source exists for the mapped topics."})
        return manifest
    manifest.append({"type": "evidence_insufficient", "reason": "The question has no confirmed topic mapping."})
    return manifest


def _task(question: AssessmentQuestion, answer: AssessmentAnswer | None, points: list[dict], sources: list[dict],
          subject_policy: subject_marking.SubjectPolicy, deterministic: dict, handwriting: dict | None,
          pass_one: dict | None = None) -> str:
    command_word = question.prompt.strip().split(" ", 1)[0] if question.prompt.strip() else "Answer"
    payload = {"question": {"number": question.question_number, "sharedStem": question.shared_stem,
        "prompt": question.prompt, "maximumMarks": question.marks, "commandWord": command_word,
        "equations": question.equations}, "studentAnswer": answer.answer_text if answer else "",
        "studentFileId": answer.file_id if answer else None, "officialMarkingPoints": points,
        "scoringRules": question.rubric.get("scoringRules"),
        "acceptedAlternatives": question.rubric.get("alternatives", []),
        "examinerAdvice": question.rubric.get("examinerAdvice", []),
        "commonMistakes": question.rubric.get("commonMistakes", []), "sourceEvidence": sources,
        "subjectMarkingPolicy": {"engine": subject_policy.name, "version": subject_marking.ENGINE_VERSION,
            "dimensions": subject_policy.dimensions, "instructions": subject_policy.instructions},
        "deterministicChecks": deterministic, "handwriting": handwriting}
    if pass_one is not None:
        payload["firstPassDecisions"] = pass_one
        payload["instruction"] = "Reconcile the first-pass decisions, then produce concise exam-ready and teaching feedback. Keep official point IDs and criteria unchanged."
    else:
        payload["instruction"] = "Decide every official marking point independently from meaning and method. Quote or precisely identify student evidence even when the point is missed."
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


def _generate(db: Session, settings: Settings, request: AIRequest, *, operation_id=None) -> AIResult:
    # Provider routing commits usage/health independently; keep assessment locks intact.
    with Session(bind=db.get_bind()) as provider_db:
        return AIAccountRouter(provider_db, settings).generate(request, operation_id=operation_id)


def _metered_generation(db, settings, request, student_id):
    operation_id = uuid.uuid4()
    operation = f"assessment_operation_{operation_id.hex}"
    reserve_tokens = len(request.instructions.encode()) + len(request.task.encode()) + settings.ai_max_output_tokens
    # Provider activity survives a failed grading transaction.
    with Session(bind=db.get_bind()) as ledger_db:
        if settings.student_coins_enforced:
            student_coins.reserve(ledger_db, student_id, operation, "text", reserve_tokens, feature="assessment")
        invocation = AIInvocation(actor_id=student_id, provider="account-router", model="ordered-account",
            purpose="assessment", prompt_name=request.prompt_name, prompt_version=request.prompt_version,
            schema_name=request.output_type.__name__, status="processing",
            request_metadata={"operationRef": operation, "providerOperationId": str(operation_id)})
        ledger_db.add(invocation)
        ledger_db.commit()
        try:
            result = _generate(db, settings, request, operation_id=operation_id)
        except Exception as exc:
            if settings.student_coins_enforced:
                student_coins.finish(ledger_db, student_id, operation)
            invocation.status = "failed"
            invocation.error_code = getattr(exc, "code", "assessment_generation_failed")
            invocation.completed_at = datetime.now(timezone.utc)
            ledger_db.commit()
            raise
        invocation.status = "completed"
        invocation.provider, invocation.model = result.provider, result.model
        invocation.response_id, invocation.latency_ms = result.response_id, result.latency_ms
        invocation.input_tokens, invocation.output_tokens = result.usage.input_tokens, result.usage.output_tokens
        invocation.total_tokens, invocation.attempt_count = result.usage.total_tokens, result.attempt_count
        invocation.request_metadata = {**invocation.request_metadata,
            "estimatedUsd": student_coins.estimate(settings, result.model, invocation.input_tokens, invocation.output_tokens),
            "usdRatesPerMillion": settings.ai_usd_rates.get(result.model)}
        invocation.completed_at = datetime.now(timezone.utc)
        if settings.student_coins_enforced:
            student_coins.finish(ledger_db, student_id, operation, result.usage.total_tokens)
        ledger_db.commit()
        return result


def _validate(decisions, points: list[dict], question_marks: int, rules=None, answer_text=None) -> int:
    if rules is not None:
        return marking_rules.score(decisions, points, question_marks, rules, answer_text)[0]
    expected = {point["pointId"]: point for point in points}
    if len(decisions) != len(expected) or set(row.pointId for row in decisions) != set(expected):
        raise DomainError("assessment_output_invalid", "AKURU did not assess every approved marking point exactly once.", 422)
    total = 0
    for row in decisions:
        point = expected[row.pointId]
        if row.criterion != point["criterion"] or row.maxMarks != point["maxMarks"]:
            raise DomainError("assessment_output_invalid", "AKURU changed an approved marking point.", 422)
        total += row.marksAwarded
    if total > question_marks:
        raise DomainError("assessment_output_invalid", "AKURU attempted to award more than the question maximum.", 422)
    return total


def result_response(row: AssessmentResult) -> dict:
    pending_drawing = row.status == "needs_review" and (row.subject_engine == "drawing" or row.deterministic_checks.get("scorePending"))
    return ({"id": row.id, "version": row.version_number, "status": row.status,
            "awardedMarks": None if pending_drawing else row.awarded_marks, "maxMarks": row.max_marks, "confidence": row.confidence,
            "markingDecisions": [] if pending_drawing else row.marking_decisions, "strengths": row.strengths,
            "smallMistakes": row.small_mistakes, "conceptualMistakes": row.conceptual_mistakes,
            "improvedAnswer": "Awaiting review; no model answer has been released." if pending_drawing else row.improved_answer, "teachingExplanation": "Your answer is saved and awaiting review. No score has been released." if pending_drawing else row.teaching_explanation,
            "topicEvidence": row.topic_evidence, "recommendations": row.recommendations,
            "reviewReasons": row.review_reasons, "createdAt": row.created_at}
            | {"subjectEngine": row.subject_engine, "subjectEngineVersion": row.subject_engine_version,
               "deterministicChecks": row.deterministic_checks})

def audit_results(db: Session) -> dict:
    rows = db.execute(select(AssessmentResult, AssessmentQuestion, Assessment, User).join(
        AssessmentQuestion, AssessmentQuestion.id == AssessmentResult.question_id).join(
        Assessment, Assessment.id == AssessmentResult.assessment_id).join(
        User, User.id == Assessment.student_id).order_by(AssessmentResult.created_at.desc())).all()
    answers = {(row.assessment_id, row.question_id): row for row in db.scalars(select(AssessmentAnswer)).all()}
    return {"results": [{"answer": answers[(a.id, q.id)].answer_text if (a.id, q.id) in answers else "",
        "drawingUrls": {part: f"/api/v1/assessments/{a.id}/working/{file_id}" for part, file_id in answers[(a.id, q.id)].drawing_files.items()} if (a.id,q.id) in answers else {},
        "workingUrl": f"/api/v1/assessments/{a.id}/working/{answers[(a.id, q.id)].file_id}" if (a.id, q.id) in answers and answers[(a.id, q.id)].file_id else None,
        "resultId": r.id, "assessmentId": a.id, "questionId": q.id,
        "studentId": a.student_id, "studentName": u.display_name, "subjectId": a.subject_id,
        "assessmentTitle": a.title, "questionNumber": q.question_number, "questionPrompt": q.prompt,
        "version": r.version_number, "status": r.status, "awardedMarks": r.awarded_marks, "maxMarks": r.max_marks,
        "confidence": r.confidence, "provider": r.provider, "model": r.model, "promptName": r.prompt_name,
        "promptVersion": r.prompt_version, "subjectEngine": r.subject_engine,
        "subjectEngineVersion": r.subject_engine_version, "reviewReasons": r.review_reasons,
        "markingDecisions": r.marking_decisions, "strengths": r.strengths, "smallMistakes": r.small_mistakes,
        "conceptualMistakes": r.conceptual_mistakes, "improvedAnswer": r.improved_answer,
        "teachingExplanation": r.teaching_explanation, "deterministicChecks": r.deterministic_checks,
        "sourceManifest": r.source_manifest, "createdAt": r.created_at} for r, q, a, u in rows]}


def latest_results(db: Session, assessment_id: uuid.UUID) -> dict[uuid.UUID, AssessmentResult]:
    rows = db.scalars(select(AssessmentResult).where(AssessmentResult.assessment_id == assessment_id).order_by(
        AssessmentResult.question_id, AssessmentResult.version_number.desc())).all()
    result = {}
    for row in rows:
        result.setdefault(row.question_id, row)
    return result


def mark_text_answer(db, settings, question, answer, points, sources, selected_policy,
                     deterministic, handwriting, answer_text, metadata, generate):
    """Run the same two marking passes and deterministic allocation for any text answer."""
    if (question.rubric.get("scoringRules") or {}).get("deterministic"):
        from . import deterministic_scoring, deterministic_validation
        deterministic_validation.require_frozen_certificate(db, question)
        deterministic['confidenceBasis'] = 'rule_execution_not_model_estimate'
        review = []
        try:
            if handwriting:
                raise DomainError('deterministic_requires_review', 'Handwritten/OCR answers require original review.', 409)
            awarded, final, audit = deterministic_scoring.recognize(answer_text, points, question.marks, question.rubric['scoringRules'])
            deterministic['rubricScoring'] = audit
        except DomainError as exc:
            if exc.code != 'deterministic_requires_review':
                raise
            review = [exc.message]
            from app.schemas.assessments import MarkingDecision
            awarded = 0
            final = [MarkingDecision(pointId=p['pointId'], criterion=p['criterion'], maxMarks=1,
                awarded=False, marksAwarded=0, studentEvidence=answer_text[:2000] or 'No typed answer',
                rationale='Pending human review; not an automatic zero.', confidence=1) for p in points]
            deterministic.update(scorePending=True, noModelCalls=True, recognitionReason=exc.message)
        from app.ai.base import AIUsage
        pass_one = AssessmentPassOne(decisions=final, overallConfidence=1, reviewReasons=review)
        pass_two = AssessmentPassTwo(decisions=final, confidence=1, reviewReasons=review,
            improvedAnswer='Refer to the approved marking criteria.',
            teachingExplanation='Your answer needs review; no score has been released.' if review else
                'Source-bound deterministic scoring applied. Only the highest applicable band and official score limits earn credit.')
        first = AIResult(pass_one, 'deterministic', deterministic_scoring.ENGINE, None, AIUsage(0,0,0), 0, 0)
        second = AIResult(pass_two, 'deterministic', deterministic_scoring.ENGINE, None, AIUsage(0,0,0), 0, 0)
        return first, second, awarded, final, 1, review
    prompt = get_prompt("assessment")
    try:
        instructions = f"Copy pointId, criterion and maxMarks EXACTLY from officialMarkingPoints for every decision. Do not paraphrase, reformat, fix spelling or change capitalization in criterion. For awarded points, studentEvidence must be an EXACT contiguous substring of studentAnswer, without added quotation marks, ellipses or commentary. If a point is not evidenced, do not award it. For structured rubrics, return evidence matches for every point before caps. For scoreBands, each raw decision remains a binary one-mark evidence match: never assign the band score yourself. Evaluate the full criterion including rounding, method and exclusions; the server selects the highest matching band and its score. Quote exact student wording for each awarded match. Distinct points may share evidence; synonyms for one point never create extra points. Backend code applies all caps. Do not describe unused alternatives as errors once sufficient marks are earned; do not claim a numerical total in generated feedback. {prompt.instructions} Subject policy: {selected_policy.instructions} Deterministic signals are advisory and cannot create marking points or marks."
        first = generate(db, settings, AIRequest(purpose=prompt.purpose, prompt_name=f"{prompt.name}-{selected_policy.name}-decisions",
            prompt_version=prompt.version, instructions=instructions, task=_task(question, answer, points, sources, selected_policy, deterministic, handwriting),
            output_type=AssessmentPassOne, metadata=metadata))
        _validate(first.output.decisions, points, question.marks, question.rubric.get("scoringRules"), answer_text)
        second = generate(db, settings, AIRequest(purpose=prompt.purpose, prompt_name=f"{prompt.name}-{selected_policy.name}-feedback",
            prompt_version=prompt.version, instructions=instructions, task=_task(question, answer, points, sources, selected_policy, deterministic, handwriting, first.output.model_dump()),
            output_type=AssessmentPassTwo, metadata=metadata))
    except AIProviderError as exc:
        raise DomainError(exc.code, str(exc), 503) from exc
    awarded = _validate(second.output.decisions, points, question.marks, question.rubric.get("scoringRules"), answer_text)
    if [(d.pointId, d.awarded, d.marksAwarded) for d in first.output.decisions] != [(d.pointId, d.awarded, d.marksAwarded) for d in second.output.decisions]:
        raise DomainError("assessment_reconciliation_failed", "The two marking passes disagreed; this answer requires a new assessment.", 422)
    final_decisions = second.output.decisions
    if question.rubric.get("scoringRules") is not None:
        awarded, final_decisions, allocation = marking_rules.score(second.output.decisions, points, question.marks, question.rubric["scoringRules"], answer_text)
        deterministic["rubricScoring"] = allocation
    confidence = min(first.output.overallConfidence, second.output.confidence, *(d.confidence for d in second.output.decisions))
    review = list(dict.fromkeys(first.output.reviewReasons + second.output.reviewReasons))
    return first, second, awarded, final_decisions, confidence, review


def evaluate(db: Session, settings: Settings, assessment: Assessment, request_key: str, *, generator=None) -> None:
    def generate(mark_db, mark_settings, request):
        if generator is not None:
            return generator(mark_db, mark_settings, request)
        return _metered_generation(mark_db, mark_settings, request, assessment.student_id)

    assessment = db.scalar(select(Assessment).where(Assessment.id == assessment.id).with_for_update())
    if assessment.status not in {"submitted", "expired"} or not assessment.submitted_at:
        raise DomainError("assessment_submission_required", "Submit the assessment before AKURU marks it.", 409)
    questions = db.scalars(select(AssessmentQuestion).where(AssessmentQuestion.assessment_id == assessment.id).order_by(AssessmentQuestion.sequence)).all()
    chat_questions = [q for q in questions if q.tutor_paper_release_id]
    model_chat_questions = [q for q in chat_questions if not (q.rubric.get("scoringRules") or {}).get("deterministic")]
    if chat_questions:
        from .tutor_past_papers import authorize_assessment
        from app.security import Principal
        authorize_assessment(db, settings, Principal(user=db.get(User, assessment.student_id), session=None), assessment)
    if model_chat_questions:
        from app.models import AIProviderAccount
        from app.security import Principal
        from app.services.tutor_past_papers import authorize_assessment
        principal = Principal(user=db.get(User, assessment.student_id), session=None)
        authorize_assessment(db, settings, principal, assessment)
        selected = db.scalar(select(AIProviderAccount).where(AIProviderAccount.enabled.is_(True)).order_by(AIProviderAccount.priority))
        model = selected.model if selected else settings.openai_model or "unconfigured"
        allowed, reason = evaluations.automatic_feedback_allowed(db, assessment.subject_id, 1.0, model, get_prompt("assessment").version)
        if not allowed and any(not q.rubric.get("drawingParts") for q in model_chat_questions):
            raise DomainError("assessment_feedback_not_released", reason, 409)
        if generator is None:
            from app.services import tutor_agent
            def generate(mark_db, mark_settings, request):
                request.metadata["session_ref"] = chat_questions[0].rubric["tutorSessionRef"]
                return tutor_agent._invoke(mark_db, mark_settings, principal, request, uuid.uuid4(), None)
    request_count = sum((1 if settings.assessment_drawing_suggestions_enabled else 0) if q.rubric.get("drawingParts") else 0 if (q.rubric.get("scoringRules") or {}).get("deterministic") else 2 for q in questions)
    if request_count:
        usage_limits.reserve_assessment(db, settings, assessment, request_key, request_count)
    used_tokens = 0
    answers = {row.question_id: row for row in db.scalars(select(AssessmentAnswer).where(AssessmentAnswer.assessment_id == assessment.id)).all()}
    prompt = get_prompt("assessment")
    for question in questions:
        existing = db.scalar(select(AssessmentResult).where(AssessmentResult.assessment_id == assessment.id,
            AssessmentResult.question_id == question.id, AssessmentResult.request_key == request_key))
        if existing:
            continue
        answer = answers.get(question.id); points = _official_points(question)
        if question.rubric.get("drawingParts"):
            from app.services.answer_visuals import queue_manual_result
            pending = queue_manual_result(db, assessment, question, answer, points, request_key)
            if settings.assessment_drawing_suggestions_enabled and answer and (answer.file_id or answer.drawing_files):
                from app.services import drawing_assessment
                from app.storage import get_storage
                try:
                    ids = list(answer.drawing_files.values()) or [answer.file_id]
                    working = [db.get(AssessmentWorkingFile, uuid.UUID(file_id)) for file_id in ids]
                    if any(not file or file.student_id != assessment.student_id or file.assessment_id != assessment.id for file in working):
                        raise DomainError("drawing_missing", "Original drawing unavailable.", 409)
                    suggestion = drawing_assessment.propose(db, get_storage(), settings, question, answer, working, points, generate)
                    used_tokens += suggestion.usage.total_tokens or 0
                    awarded = _validate(suggestion.output.decisions, points, question.marks, question.rubric.get("scoringRules"))
                    pending.awarded_marks = awarded
                    pending.marking_decisions = [d.model_dump() for d in suggestion.output.decisions]
                    pending.pass_one_output = suggestion.output.model_dump()
                    pending.provider, pending.model = suggestion.provider, suggestion.model
                    pending.confidence = suggestion.output.confidence
                    pending.improved_answer = suggestion.output.improvedAnswer
                    pending.teaching_explanation = suggestion.output.teachingExplanation
                    pending.review_reasons = list(dict.fromkeys(pending.review_reasons + suggestion.output.reviewReasons))
                    pending.deterministic_checks = {"manualOnly": True, "scorePending": True, "visualProposal": True}
                except (AIProviderError, DomainError, FileNotFoundError, ValueError) as exc:
                    pending.review_reasons = pending.review_reasons + ["Visual proposal unavailable; inspect the original drawing manually."]
            continue
        selected_policy = subject_marking.policy(assessment.subject_id)
        working = None
        if answer and answer.file_id:
            try: working = db.get(AssessmentWorkingFile, uuid.UUID(answer.file_id))
            except ValueError: working = None
        handwriting = ({"fileId": str(working.id), "ocrText": working.ocr_text,
            "ocrConfidence": working.ocr_confidence, "originalAvailableForReview": True}
            if working else None)
        answer_text = "\n".join(value for value in [answer.answer_text if answer else "", working.ocr_text if working else ""] if value)
        deterministic = subject_marking.analyze(assessment.subject_id, question.prompt, answer_text, question.rubric, handwriting)
        sources = _sources(db, question, settings.assessment_context_chunks)
        sources.append({"type": "assessment_prompt", "name": prompt.name, "version": prompt.version,
                        "instructions": prompt.instructions})
        material = json.dumps({"answer": answer.answer_text if answer else "", "file": answer.file_id if answer else None,
            "question": question.prompt, "rubric": question.rubric, "sources": sources}, sort_keys=True)
        input_hash = hashlib.sha256(material.encode()).hexdigest()
        metadata = {"learner_ref": usage_limits.pseudonymous_student_id(settings, assessment.student_id), "subject_id": assessment.subject_id}
        first, second, awarded, final_decisions, confidence, review = mark_text_answer(
            db, settings, question, answer, points, sources, selected_policy, deterministic,
            handwriting, answer_text, metadata, generate)
        used_tokens += (first.usage.total_tokens or 0) + (second.usage.total_tokens or 0)
        if working and working.ocr_confidence < settings.assessment_ocr_review_threshold:
            review.append(f"Handwriting OCR confidence {working.ocr_confidence:.2f} is below the {settings.assessment_ocr_review_threshold:.2f} review threshold; inspect the original image.")
        if confidence < settings.assessment_confidence_threshold:
            review.append(f"Confidence {confidence:.2f} is below the {settings.assessment_confidence_threshold:.2f} publication threshold.")
        if assessment.subject_id == "english" and confidence < 0.9:
            review.append("Subjective English response requires review below 0.90 confidence.")
        if second.provider != "deterministic" and selected_policy.subjective and not all(deterministic.get("rubricCoverage", {}).values()):
            review.append(f"The approved {selected_policy.name.title()} rubric does not explicitly cover every required dimension.")
        if second.provider == 'deterministic':
            automatic_allowed, gate_reason = True, ''
        else:
            automatic_allowed, gate_reason = evaluations.automatic_feedback_allowed(
                db, assessment.subject_id, confidence, second.model, prompt.version
            )
        if not automatic_allowed:
            review.append(gate_reason)
        version = (db.scalar(select(func.max(AssessmentResult.version_number)).where(AssessmentResult.question_id == question.id)) or 0) + 1
        row = AssessmentResult(assessment_id=assessment.id, question_id=question.id, version_number=version,
            schema_version=SCHEMA_VERSION, status="needs_review" if review else "published",
            answer_revision=answer.save_revision if answer else 0, input_hash=input_hash, request_key=request_key,
            awarded_marks=awarded, max_marks=question.marks, confidence=confidence,
            marking_decisions=[d.model_dump() | ({"creditState": deterministic["rubricScoring"]["pointOutcomes"][d.pointId]} if "rubricScoring" in deterministic else {}) for d in final_decisions], strengths=second.output.strengths,
            small_mistakes=second.output.smallMistakes, conceptual_mistakes=second.output.conceptualMistakes,
            improved_answer=second.output.improvedAnswer, teaching_explanation=second.output.teachingExplanation,
            topic_evidence=[item.model_dump(mode="json") for item in second.output.topicEvidence], recommendations=second.output.recommendations,
            review_reasons=review, provider=second.provider, model=second.model,
            prompt_name='deterministic-answer-recognition' if second.provider == 'deterministic' else prompt.name,
            prompt_version=second.model if second.provider == 'deterministic' else prompt.version, rubric_snapshot=question.rubric, source_manifest=sources,
            pass_one_output=first.output.model_dump(), pass_two_output=second.output.model_dump(),
            subject_engine=second.model if second.provider == 'deterministic' else selected_policy.name,
            subject_engine_version=second.model if second.provider == 'deterministic' else subject_marking.ENGINE_VERSION,
            deterministic_checks=deterministic)
        db.add(row); db.flush()
        mastery.record_result(db, row, commit=False)
        weaknesses.record_result(db, row, commit=False)
    if request_count:
        usage_limits.record_tokens(db, assessment, request_key, used_tokens)
    db.commit()
