"""Report the question experience as it existed at submission time."""
from copy import deepcopy
import json
from urllib.parse import quote
from typing import Annotated, Literal
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, tuple_
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from app.database import get_db
from app.errors import DomainError
from app.models import AuditEvent, DocumentAsset, PracticeFeedback, StudentProfile, StudentRollout, TutorPaperRelease, TutorQuestionSet, TutorSession, TutorTurn, User
from app.permissions import require_csrf_roles, require_roles
from app.security import Principal
from app.services import tutor_question_sets
from app.storage.factory import get_storage
from app.storage.base import ObjectStorage

router = APIRouter(tags=["practice feedback"])
DB = Annotated[Session, Depends(get_db)]
Admin = Annotated[Principal, Depends(require_roles("admin"))]
AdminWrite = Annotated[Principal, Depends(require_csrf_roles("admin"))]
Student = Annotated[Principal, Depends(require_roles("student"))]
StudentWrite = Annotated[Principal, Depends(require_csrf_roles("student"))]
Area = Literal["question", "visual", "hint", "method", "answer", "scoring", "tutor", "other"]
Status = Literal["new", "in_review", "resolved"]


class PracticeFeedbackDetail(BaseModel):
    model_config = {"extra": "forbid"}
    sentiment: Literal["good", "improve"] | None = None
    comment: str = Field("", max_length=500)


class PracticeFeedbackSubmission(BaseModel):
    model_config = {"extra": "forbid"}
    setRef: str = Field(min_length=1, max_length=56)
    rating: int = Field(ge=1, le=5, strict=True)
    areas: list[Area] = Field(default_factory=list, max_length=8)
    comment: str = Field("", max_length=2000)
    details: dict[Area, PracticeFeedbackDetail] = Field(default_factory=dict)
    responseRef: str | None = Field(None, max_length=48)


class PracticeFeedbackAccess(BaseModel):
    model_config = {"extra": "forbid"}
    enabled: bool


class PracticeFeedbackReview(BaseModel):
    model_config = {"extra": "forbid"}
    status: Status
    note: str = Field("", max_length=4000)


def eligible(db, student_id):
    rollout = db.get(StudentRollout, student_id)
    return bool(rollout and rollout.premier and rollout.practice_feedback)


@router.get("/practice/feedback/access", response_model=PracticeFeedbackAccess)
def access(db: DB, principal: Student):
    return PracticeFeedbackAccess(enabled=eligible(db, principal.user.id))


def learner(db, account_ref):
    user = db.scalar(select(User).where(User.public_ref == account_ref, User.role == "student"))
    if user is None:
        raise DomainError("student_not_found", "Student not found.", 404)
    return user


@router.get("/admin/practice/feedback/access/{account_ref}")
def learner_access(account_ref: str, db: DB, _: Admin):
    user = learner(db, account_ref)
    rollout = db.get(StudentRollout, user.id)
    return {"enabled": eligible(db, user.id), "premier": bool(rollout and rollout.premier)}


@router.post("/admin/practice/feedback/access/{account_ref}")
def change_access(account_ref: str, payload: PracticeFeedbackAccess, db: DB, principal: AdminWrite):
    user = learner(db, account_ref)
    db.get(StudentProfile, user.id, with_for_update=True)
    rollout = db.get(StudentRollout, user.id, with_for_update=True)
    if not rollout or not rollout.premier:
        raise DomainError("premier_required", "Select Premier Student before enabling feedback.", 409)
    rollout.practice_feedback = payload.enabled
    db.add(AuditEvent(actor_id=principal.user.id, action="practice.feedback_access_updated",
                      target_type="student", target_id=account_ref, event_data=payload.model_dump()))
    db.commit()
    return {"enabled": payload.enabled, "premier": True}


def _occurrence(db, student_id, set_ref):
    row = db.scalar(select(TutorQuestionSet).join(TutorSession).where(
        TutorQuestionSet.student_id == student_id, TutorSession.student_id == student_id,
        TutorSession.channel == "guided", TutorQuestionSet.public_ref == set_ref,
    ).with_for_update(of=TutorQuestionSet))
    if not row or not row.provenance.get("guidedPractice") or len(row.items) != 1:
        raise DomainError("feedback_question_not_found", "Practice question not found.", 404)
    return row


def _exchanges(db, row):
    turns = db.scalars(select(TutorTurn).where(
        TutorTurn.session_id == row.session_id, TutorTurn.role == "assistant", TutorTurn.purged_at.is_(None),
        TutorTurn.response_data["practiceSet"]["setRef"].as_string() == row.public_ref,
    ).order_by(TutorTurn.sequence))
    for turn in turns:
        state = turn.response_data.get("practiceSet") or {}
        if turn.content.startswith(("**Hint**", "**Explain the method**")) or state.get("feedback") or state.get("itemStatus") == "revealed":
            yield {"ref": turn.public_ref, "text": turn.content}
    from app.api.v1 import practice_tutor

    tutor = practice_tutor.conversation(db, row.student_id, row.public_ref)
    previous = None
    for turn in practice_tutor.turns(db, tutor):
        if turn["role"] == "student":
            previous = turn["content"]
        else:
            yield {"ref": turn["ref"], "text": turn["content"], "kind": "practice_tutor",
                   "studentMessage": previous}


def bonus_xp(details, comment):
    def words(value):
        return sum(any(char.isalnum() for char in word) for word in value.split())

    return 10 + 5 * words(comment) + sum(
        (10 if value["sentiment"] else 0) + 5 * words(value["comment"]) for value in details.values())


def can_earn_bonus(db, student_id, row):
    release = db.get(TutorPaperRelease, UUID(row.items[0]["releaseId"]))
    return bool(release and not db.scalar(select(PracticeFeedback.id).where(
        PracticeFeedback.student_id == student_id, PracticeFeedback.question_id == release.question_id,
        PracticeFeedback.part_label == release.part_label, PracticeFeedback.xp_awarded.is_(True),
    ).limit(1)))


@router.get("/practice/feedback/{set_ref}")
def get_submission(set_ref: str, db: DB, principal: Student):
    if not eligible(db, principal.user.id):
        raise DomainError("feedback_disabled", "Practice feedback is unavailable for your account.", 403)
    row = _occurrence(db, principal.user.id, set_ref)
    saved = db.scalar(select(PracticeFeedback).where(PracticeFeedback.set_id == row.id))
    if saved and saved.context.get("redacted"):
        raise DomainError("feedback_unavailable", "This report was removed.", 409)
    exchanges = saved.context["exchanges"] if saved else list(_exchanges(db, row))
    return {"responses": exchanges, "canEarnBonusXp": not saved and can_earn_bonus(db, principal.user.id, row), "saved": None if not saved else {
        "rating": saved.rating, "areas": saved.areas, "comment": saved.comment, "responseRef": saved.response_ref,
        "details": saved.context.get("feedbackDetails", {}),
    }}


@router.post("/practice/feedback")
def submit(payload: PracticeFeedbackSubmission, db: DB, principal: StudentWrite):
    student_id = principal.user.id
    # Serialize report creation and reward checks across concurrent question occurrences.
    db.get(StudentProfile, student_id, with_for_update=True)
    if not eligible(db, student_id):
        raise DomainError("feedback_disabled", "Practice feedback is unavailable for your account.", 403)
    row = _occurrence(db, student_id, payload.setRef)
    saved = db.scalar(select(PracticeFeedback).where(PracticeFeedback.set_id == row.id))
    if saved and saved.context.get("redacted"):
        raise DomainError("feedback_unavailable", "This report was removed.", 409)
    exchanges = saved.context["exchanges"] if saved else list(_exchanges(db, row))
    if payload.responseRef and not any(exchange["ref"] == payload.responseRef for exchange in exchanges):
        raise DomainError("feedback_response_invalid", "Select a response for this question.", 422)
    details = {area: {"sentiment": detail.sentiment, "comment": detail.comment.strip()}
               for area, detail in payload.details.items() if detail.sentiment or detail.comment.strip()}
    legacy_areas = [area for area in payload.areas if not saved or area not in saved.context.get("feedbackDetails", {})]
    areas = list(dict.fromkeys([*legacy_areas, *details]))
    awarded = False
    if saved is None:
        item = row.items[0]
        release = db.get(TutorPaperRelease, UUID(item["releaseId"]))
        if release is None:
            raise DomainError("feedback_question_not_found", "Practice question not found.", 404)
        state = tutor_question_sets._state(row)
        awarded = can_earn_bonus(db, student_id, row)
        saved = PracticeFeedback(student_id=student_id, set_id=row.id, question_id=release.question_id,
            part_label=release.part_label, release_id=release.id, xp_awarded=awarded,
            context={"question": state.question, "answer": state.answer, "feedback": state.feedback,
                     "working": state.working, "answerRevealed": bool(item.get("revealed")),
                     "revision": release.revision, "questionNumber": release.snapshot["number"],
                     "subjectId": release.snapshot["subjectId"],
                     "paperId": release.snapshot["paperId"], "topicRefs": row.topic_refs, "topics": state.topicTitles,
                     "exchanges": exchanges})
        db.add(saved)
    elif (saved.rating, saved.areas, saved.comment, saved.response_ref, saved.context.get("feedbackDetails", {})) != (
            payload.rating, areas, payload.comment.strip(), payload.responseRef, details):
        db.add(AuditEvent(actor_id=student_id, action="practice.feedback_edited",
                          target_type="practice_feedback", target_id=str(saved.id), event_data={}))
        saved.status = "new"
    saved.rating = payload.rating
    saved.areas = areas
    award = bonus_xp(details, payload.comment) if awarded else 0
    saved.context = {**saved.context, "feedbackDetails": details}
    if award:
        saved.context = {**saved.context, "bonusXp": award}
    saved.comment = payload.comment.strip()
    saved.response_ref = payload.responseRef
    db.commit()
    return {"id": saved.id, "rating": saved.rating, "xpAwarded": award}


def report(row, user):
    return {"id": row.id, "student": user.display_name, "studentRef": user.public_ref, "status": row.status,
            "rating": row.rating, "areas": row.areas, "createdAt": row.created_at,
            "questionId": row.question_id, "partLabel": row.part_label,
            "questionLabel": row.context["question"].get("label"), "paper": row.context["question"].get("sourceLabel"),
            "subjectId": row.context["subjectId"], "revision": row.context["revision"]}


@router.get("/admin/practice/feedback")
def queue(db: DB, _: Admin, page: int = Query(1, ge=1), status: Status | None = None,
          rating: int | None = Query(None, ge=1, le=5), area: Area | None = None, subject: str | None = None,
          paper: str | None = None, topic: str | None = None, question: UUID | None = None,
          search: str | None = Query(None, max_length=160),
          part: str | None = None, since: datetime | None = None, until: datetime | None = None):
    entry = PracticeFeedback
    query = select(entry, User).join(User, User.id == entry.student_id).where(entry.context["redacted"].as_string().is_(None))
    for field, value in ((entry.status, status), (entry.rating, rating), (entry.question_id, question),
                         (entry.part_label, part), (entry.context["subjectId"].as_string(), subject),
                         (entry.context["paperId"].as_string(), paper)):
        if value is not None:
            query = query.where(field == value)
    if area:
        query = query.where(entry.areas.cast(JSONB).contains([area]))
    if topic:
        query = query.where(entry.context["topicRefs"].cast(JSONB).contains([topic]))
    if search and search.strip():
        term = search.strip()
        query = query.where(or_(entry.context["question"]["sourceLabel"].as_string().icontains(term, autoescape=True),
                                entry.context["question"]["label"].as_string().icontains(term, autoescape=True),
                                User.display_name.icontains(term, autoescape=True)))
    if since:
        query = query.where(entry.created_at >= since)
    if until:
        query = query.where(entry.created_at <= until)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(entry.created_at.desc(), entry.id.desc()).offset((page - 1) * 25).limit(25)).all()
    keys = {(row.question_id, row.part_label) for row, _ in rows}
    distributions = {key: {str(value): 0 for value in range(1, 6)} for key in keys}
    if keys:
        counts = db.execute(select(entry.question_id, entry.part_label, entry.rating, func.count()).where(
            tuple_(entry.question_id, entry.part_label).in_(keys), entry.context["redacted"].as_string().is_(None)).group_by(entry.question_id, entry.part_label, entry.rating))
        for question_id, label, value, count in counts:
            distributions[question_id, label][str(value)] = count
    return {"total": total, "pageSize": 25, "items": [
        {**report(row, user), "distribution": distributions[row.question_id, row.part_label]} for row, user in rows]}


def _report(db, report_id):
    found = db.execute(select(PracticeFeedback, User).join(User, User.id == PracticeFeedback.student_id)
                       .where(PracticeFeedback.id == report_id)).one_or_none()
    if found is None or found[0].context.get("redacted"):
        raise DomainError("feedback_not_found", "Practice feedback not found.", 404)
    return found


@router.get("/admin/practice/feedback/{report_id}")
def detail(report_id: UUID, db: DB, _: Admin):
    row, user = _report(db, report_id)
    context = deepcopy(row.context)
    for key in ("assets", "answerAssets"):
        for visual in context["question"].get(key, []):
            visual["url"] = f"/api/v1/admin/practice/feedback/{row.id}/assets/{visual['url'].rsplit('/', 1)[-1]}"
    if context["working"]:
        context["working"]["url"] = f"/api/v1/admin/practice/feedback/{row.id}/working"
    return {**report(row, user), "comment": row.comment, "note": row.note,
            "responseRef": row.response_ref, "details": context.pop("feedbackDetails", {}), "context": context,
            "reviewUrl": f"/admin/exam-documents/review/{context['paperId']}?record={quote(json.dumps(str(context['questionNumber'])), safe='')}"}


@router.get("/admin/practice/feedback/{report_id}/assets/{asset_id}")
def visual(report_id: UUID, asset_id: UUID, db: DB, _: Admin,
           storage: Annotated[ObjectStorage, Depends(get_storage)]):
    row, _ = _report(db, report_id)
    question = row.context["question"]
    refs = [*question.get("assets", []), *question.get("answerAssets", [])]
    asset = db.get(DocumentAsset, asset_id) if any(
        ref["url"].rsplit("/", 1)[-1] == str(asset_id) for ref in refs) else None
    if asset is None or asset.mime_type not in {"image/png", "image/jpeg", "image/webp"}:
        raise DomainError("feedback_visual_missing", "Reported visual is unavailable.", 404)
    try:
        file = storage.get(asset.object_key, asset.mime_type)
    except FileNotFoundError:
        raise DomainError("feedback_visual_missing", "Reported visual is unavailable.", 404) from None
    return Response(content=file.content, media_type=file.content_type, headers={
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
    })


@router.get("/admin/practice/feedback/{report_id}/working")
def working(report_id: UUID, db: DB, _: Admin, storage: Annotated[ObjectStorage, Depends(get_storage)]):
    row, _ = _report(db, report_id)
    occurrence = db.get(TutorQuestionSet, row.set_id)
    saved = occurrence.items[0].get("working") if row.context.get("working") and occurrence else None
    if not saved:
        raise DomainError("feedback_working_missing", "Reported working is unavailable.", 404)
    try:
        file = storage.get(saved["key"], saved["mime"])
    except FileNotFoundError:
        raise DomainError("feedback_working_missing", "Reported working is unavailable.", 404) from None
    return Response(content=file.content, media_type=file.content_type, headers={
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(saved["name"], safe=""),
    })


@router.patch("/admin/practice/feedback/{report_id}")
def review(report_id: UUID, payload: PracticeFeedbackReview, db: DB, principal: AdminWrite):
    row = db.get(PracticeFeedback, report_id, with_for_update=True)
    if row is None or row.context.get("redacted"):
        raise DomainError("feedback_not_found", "Practice feedback not found.", 404)
    db.add(AuditEvent(actor_id=principal.user.id, action="practice.feedback_reviewed", target_type="practice_feedback",
                      target_id=str(row.id), event_data={"from": row.status, "to": payload.status}))
    row.status = payload.status
    row.note = payload.note.strip()
    db.commit()
    return {"status": row.status, "note": row.note}
