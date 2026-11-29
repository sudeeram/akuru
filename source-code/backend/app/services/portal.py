import uuid
from datetime import datetime, timezone

from app.config import get_settings
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.repositories.catalog import CatalogRepository
from app.repositories.documents import DocumentRepository
from app.repositories.students import StudentRepository
from app.repositories.users import UserRepository
from app.schemas.student_avatar import public_avatar
from app.security import Principal
from app.services import course_enrolment, assessments, guided_rewards, mastery, study_plans, tutor_release, weaknesses
from app.models import Assessment, Textbook, TextbookGroup, TextbookTopic, TextbookTopicDocument, StudentTutorPilot


GRADES = ("Grade 10", "Grade 11")
TERMS = ("Term1", "Term2", "Term3")
DOCUMENT_KINDS = ("Textbook", "Past paper", "Marking scheme", "Examiner report", "Reference material")
SUBJECT_PRESENTATION = {
    "english": ("Aa", "#8b5cf6", "Language and literature"),
    "maths": ("∑", "#2563eb", "Number and problem solving"),
    "ict": ("⌘", "#0891b2", "Information and communication technology"),
    "biology": ("🧬", "#16a34a", "Living systems"),
    "chemistry": ("⚗", "#ea580c", "Matter and reactions"),
    "physics": ("⚡", "#7c3aed", "Forces, energy and waves"),
    "french": ("Fr", "#db2777", "French language"),
    "human-biology": ("♡", "#dc2626", "Human systems"),
}


def student_rows(db: Session, principal: Principal) -> list[dict]:
    repository = StudentRepository(db)
    show_tutor_release = principal.user.role == "admin" and not principal.user.must_change_password
    scoped_release = get_settings().tutor_text_pilot if show_tutor_release else None
    overrides = {row.student_id: row for row in db.scalars(select(StudentTutorPilot))} if show_tutor_release else {}
    now = datetime.now(timezone.utc)
    result = []
    course_only = course_enrolment.enabled()
    for user, profile in repository.visible_students(principal.user.role, principal.user.id):
        progression = [] if course_only else repository.progression(user.id)
        subject_ids = repository.subject_ids(user.id)
        current = next((row for row in progression if row.is_current), progression[-1] if progression else None)
        level = course_enrolment.COURSES.get(profile.course_id, "") if course_only else "iGCSE"
        row = {
            "id": str(user.id),
            "username": user.username,
            "name": user.display_name,
            "initial": user.display_name[:1].upper(),
            "parentId": str(profile.parent_id),
            "avatar": public_avatar(profile.avatar_config),
            "level": level,
            "courseId": profile.course_id,
            "grade": f"Grade {current.grade}" if current else "",
            "term": f"Term{current.term}" if current else "",
            "progression": [
                {"grade": f"Grade {row.grade}", "term": f"Term{row.term}"} for row in progression
            ],
            "subjects": subject_ids,
            "courses": {
                subject_id: {"level": level, "syllabus": "Not configured"}
                for subject_id in subject_ids
            },
            "needsConfiguration": not bool(profile.course_id) if course_only else not bool(current and subject_ids),
            "accountRef": user.public_ref,
            "lastLoginAt": user.last_login_at.isoformat() if user.last_login_at else None,
        }
        if principal.user.role == "admin":
            row["pastPaperChatEnabled"] = profile.past_paper_chat_enabled
        if show_tutor_release:
            row["tutorRelease"] = tutor_release.summary(scoped_release, user.id, overrides.get(user.id), now)
        result.append(row)
    return result


def get_portal_state(db: Session, principal: Principal) -> dict:
    if principal.user.role == "operator":
        user = principal.user
        return {
            "user": {"id": str(user.id), "username": user.username, "name": user.display_name,
                     "role": user.role, "mustChangePassword": user.must_change_password},
            "catalog": {**{key: [] for key in ("courses", "activeCourses", "grades", "terms", "kinds", "progressionPairs")},
                        "courseOnlyEnrolment": course_enrolment.enabled(),
                        "courseSubjects": course_enrolment.options(db) if course_enrolment.enabled() else {}},
            "accounts": [], "subjects": [], "students": [],

        }
    catalog = CatalogRepository(db)
    courses = catalog.courses()
    subjects = catalog.subjects()
    accounts = []
    if principal.user.role == "admin" and not principal.user.must_change_password:
        accounts = [
            {"id": str(user.id), "publicRef": user.public_ref, "username": user.username,
             "name": user.display_name, "role": user.role,
             "lastLoginAt": user.last_login_at.isoformat() if user.last_login_at else None}
            for user in UserRepository(db).portal_accounts()
        ]
    document_kind_labels = {
        "textbook": "Textbook",
        "reference": "Reference material",
        "past_paper": "Past paper",
        "mark_scheme": "Marking scheme",
        "examiner_report": "Examiner report",
    }
    portal_documents = []
    if principal.user.role == "admin" and not principal.user.must_change_password:
        portal_documents = []
        document_repository = DocumentRepository(db)
        for document, _version in document_repository.active_documents():
            job = document_repository.latest_job(document.id)
            topic_context = db.execute(select(
                Textbook.public_ref, Textbook.title, TextbookGroup.code, TextbookGroup.title,
                TextbookTopic.public_ref, TextbookTopic.code, TextbookTopic.title,
                TextbookTopicDocument.role, TextbookTopicDocument.review_status,
            ).join(TextbookGroup, TextbookGroup.textbook_id == Textbook.id)
              .join(TextbookTopic, TextbookTopic.group_id == TextbookGroup.id)
              .join(TextbookTopicDocument, TextbookTopicDocument.topic_id == TextbookTopic.id)
              .where(TextbookTopicDocument.document_id == document.id).limit(1)).first()
            portal_documents.append({
                "publicRef": f"document_{document.id.hex}",
                "id": str(document.id),
                "name": document.title,
                "subject": document.subject_id,
                "course": course_enrolment.COURSES.get(document.course_id, document.course_id),
                "kind": document_kind_labels[document.kind],
                # The extraction job records what required review at upload time.
                # The Topic link records the current Admin review outcome for every source role.
                "status": topic_context[8] if topic_context else (job.status if job else document.review_state),
                "notes": "",
                "paperId": str(document.source_document_id) if document.source_document_id else None,
                "processingProgress": job.progress if job else 0,
                "processingError": job.error_message if job else None,
                "edition": document.edition,
                "createdAt": document.created_at.isoformat(),
                "textbookRef": topic_context[0] if topic_context else None,
                "textbookTitle": topic_context[1] if topic_context else None,
                "groupCode": topic_context[2] if topic_context else None,
                "groupTitle": topic_context[3] if topic_context else None,
                "topicRef": topic_context[4] if topic_context else None,
                "topicCode": topic_context[5] if topic_context else None,
                "topicTitle": topic_context[6] if topic_context else None,
                "sourceRole": topic_context[7] if topic_context else None,
            })
    visible_students = student_rows(db, principal) if not principal.user.must_change_password else []
    if principal.user.role == "student" and not principal.user.must_change_password:
        assessment_rows = assessments.list_assessments(db, principal).assessments
    elif principal.user.role == "parent" and visible_students:
        student_ids = [uuid.UUID(row["id"]) for row in visible_students]
        rows = db.scalars(select(Assessment).where(Assessment.student_id.in_(student_ids)).order_by(Assessment.started_at.desc())).all()
        assessment_rows = [assessments.response(db, row) for row in rows]
    else:
        assessment_rows = []
    assessment_questions = []
    assessment_attempts = []
    seen_questions = set()
    exams = []
    for item in assessment_rows:
        ids, answers, files = [], {}, {}
        for question in item.questions:
            qid = str(question.id); ids.append(qid); answers[qid] = question.answer
            if question.fileId: files[qid] = question.fileId
            if qid not in seen_questions:
                seen_questions.add(qid)
                assessment_questions.append({"id": qid, "subject": item.subjectId, "topic": item.title,
                    "title": f"Question {question.number}", "prompt": question.prompt, "marks": question.marks,
                    "type": "written", "diagram": "none", "source": "Frozen approved assessment source",
                    "answerFormat": question.answerFormat, "topicRefs": question.topicRefs, "generatedWorkedAnswerAvailable": question.generatedWorkedAnswerAvailable, "drawingParts": question.drawingParts, "drawingFiles": question.drawingFiles, "rubric": question.rubric, "assetIds": question.assetIds,
                    "visualPlacements": question.visualPlacements, "assetDescriptions": question.assetDescriptions,
                    "equations": question.equations,
                    "assessmentId": str(item.id)})
            if question.result:
                result = question.result
                assessment_attempts.append({"id": str(result.id), "studentId": str(item.studentId),
                    "subject": item.subjectId, "questionId": qid, "title": f"Question {question.number}",
                    "answer": question.answer, "fileId": str(question.fileId or ""), "hints": 0,
                    "mark": None if result.status == "needs_review" else result.awardedMarks, "maxMarks": result.maxMarks,
                    "status": "needs-review" if result.status == "needs_review" else "assessed",
                    "feedback": " ".join(result.strengths + result.smallMistakes + result.conceptualMistakes),
                    "explanation": result.teachingExplanation,
                    "points": [decision.rationale for decision in result.markingDecisions],
                    "createdAt": result.createdAt.isoformat(), "examId": str(item.id) if item.mode != "practice" else None,
                    "answerVisuals": (question.rubric or {}).get("answerVisuals", []),
                    "drawingFiles": question.drawingFiles,
                    "improvedAnswer": result.improvedAnswer, "recommendations": result.recommendations,
                    "confidence": None if result.subjectEngine.startswith("deterministic-") else result.confidence, "resultVersion": result.version,
                    "reviewReasons": result.reviewReasons, "strengths": result.strengths,
                    "smallMistakes": result.smallMistakes, "conceptualMistakes": result.conceptualMistakes,
                    "markingDecisions": [decision.model_dump(mode="json") for decision in result.markingDecisions],
                    "assessmentId": str(item.id),
                    "workingUrl": f"/api/v1/assessments/{item.id}/working/{question.fileId}" if question.fileId else None})
        exams.append({"id": str(item.id), "studentId": str(item.studentId), "subject": item.subjectId,
            "mode": item.mode, "status": item.status, "startedAt": item.startedAt.isoformat(),
            "endsAt": item.endsAt.isoformat(), "questionIds": ids, "answers": answers, "files": files,
            "feedbackVisible": item.feedbackVisible})
    mastery_full = ({row["id"]: mastery.list_mastery(db, principal, uuid.UUID(row["id"])) for row in visible_students}
        if principal.user.role in {"student", "parent"} else {})
    mastery_rows = {student_id: [topic.model_dump(mode="json") for topic in result.topics]
                    for student_id, result in mastery_full.items()}
    mastery_groups = {student_id: [group.model_dump(mode="json") for group in result.groups]
                      for student_id, result in mastery_full.items()}
    recommendation_rows = ({row["id"]: [item.model_dump(mode="json") for item in weaknesses.list_recommendations(
        db, principal, uuid.UUID(row["id"])).recommendations] for row in visible_students}
        if principal.user.role in {"student", "parent"} else {})
    plan_rows = ({row["id"]: study_plans.current(db, principal, uuid.UUID(row["id"])).model_dump(mode="json")
        for row in visible_students} if principal.user.role in {"student", "parent"} else {})
    return {
        "user": {
            "id": str(principal.user.id),
            "username": principal.user.username,
            "name": principal.user.display_name,
            "role": principal.user.role,
            "mustChangePassword": principal.user.must_change_password,
        },
        "catalog": {
            "courseOnlyEnrolment": course_enrolment.enabled(),
            "courseSubjects": course_enrolment.options(db) if course_enrolment.enabled() else {},
            "courses": [course.name for course in courses],
            "activeCourses": [course.name for course in courses if course.phase1_active or course_enrolment.enabled()],
            "grades": list(GRADES),
            "terms": list(TERMS),
            "kinds": list(DOCUMENT_KINDS),
            "progressionPairs": [{"grade": grade, "term": term} for grade in GRADES for term in TERMS],
        },
        "accounts": accounts,
        "subjects": [
            {
                "id": subject.id,
                "name": subject.name,
                "symbol": SUBJECT_PRESENTATION[subject.id][0],
                "color": SUBJECT_PRESENTATION[subject.id][1],
                "topic": SUBJECT_PRESENTATION[subject.id][2],
                "topics": [],
                "course": "iGCSE",
            }
            for subject in subjects
        ],
        "students": visible_students,
        "drafts": {},
        "questions": assessment_questions,
        "attempts": assessment_attempts,
        "todayActivity": (guided_rewards.today_activity(db, principal.user.id)
                          if principal.user.role == "student" and not principal.user.must_change_password else None),
        "assignments": [],
        "documents": portal_documents,
        "exams": exams,
        "assessmentBlueprints": [row.model_dump(mode="json") for row in assessments.list_blueprints(db, principal)] if principal.user.role in {"admin", "student"} and not principal.user.must_change_password else [],
        "officialPapers": assessments.official_papers(db, principal.user.id) if principal.user.role == "student" and not principal.user.must_change_password else [],
        "reviews": [],
        "plans": plan_rows,
        "mastery": mastery_rows,
        "masteryGroups": mastery_groups,
        "recommendations": recommendation_rows,
    }
