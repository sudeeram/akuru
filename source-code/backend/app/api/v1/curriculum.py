from typing import Annotated

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.database import get_db
from app.errors import DomainError
from app.models import (
    AuditEvent, CourseSubject, FlashcardDeck, OfficialMaterialVersion, OfficialQuestionTopicMapping,
    OfficialQuestionVersion, Subject, TextbookTopicContentVersion, TopicRetrievalPreflight,
)
from app.services import course_enrolment
from app.schemas.curriculum import CatalogResponse
from app.schemas.curriculum_plans import (
    CoverageDiagnosticResponse, CurriculumPlanResponse, PublishPlanRequest,
    QuestionPoolDiagnosticResponse, SavePlanRequest,
)
from app.permissions import require_csrf_roles, require_roles
from app.security import Principal
from app.services.curriculum import get_catalog
from app.services.curriculum_plans import (
    create_next_draft, get_plan, published_course_topics, publish_plan, question_pool_diagnostic, save_plan, student_coverage,
)


router = APIRouter(tags=["curriculum"])


@router.get("/catalog", response_model=CatalogResponse)
def catalog(
    _principal: Annotated[Principal, Depends(require_roles("admin", "parent", "student"))],
    db: Annotated[Session, Depends(get_db)],
) -> CatalogResponse:
    return get_catalog(db)


@router.get("/admin/course-readiness/{course_id}/{subject_id}")
def course_readiness(course_id: str, subject_id: str,
                     _: Annotated[Principal, Depends(require_roles("admin"))],
                     db: Annotated[Session, Depends(get_db)]):
    course_enrolment.validate(db, course_id, {subject_id})
    topics = published_course_topics(db, course_id, subject_id)
    topic_ids = {topic.id for topic, _ in topics}
    decks = set(db.scalars(select(FlashcardDeck.topic_id).join(
        TextbookTopicContentVersion, TextbookTopicContentVersion.id == FlashcardDeck.content_version_id
    ).where(FlashcardDeck.topic_id.in_(topic_ids), FlashcardDeck.status == "released",
            TextbookTopicContentVersion.status == "published"))) if topic_ids else set()
    preflights = db.execute(select(TopicRetrievalPreflight.topic_id, TopicRetrievalPreflight.passed).join(
        TextbookTopicContentVersion, TextbookTopicContentVersion.id == TopicRetrievalPreflight.content_version_id
    ).where(TopicRetrievalPreflight.topic_id.in_(topic_ids), TextbookTopicContentVersion.status == "published")
     .distinct(TopicRetrievalPreflight.topic_id).order_by(
         TopicRetrievalPreflight.topic_id, TopicRetrievalPreflight.created_at.desc(),
         TopicRetrievalPreflight.id.desc())) if topic_ids else []
    retrieval = {topic_id for topic_id, passed in preflights if passed}
    mapped = set(db.scalars(select(OfficialQuestionTopicMapping.topic_id).join(
        OfficialQuestionVersion, OfficialQuestionVersion.id == OfficialQuestionTopicMapping.question_version_id
    ).join(OfficialMaterialVersion, OfficialMaterialVersion.id == OfficialQuestionVersion.material_version_id).where(
        OfficialQuestionTopicMapping.topic_id.in_(topic_ids),
        OfficialQuestionTopicMapping.status == "confirmed", OfficialQuestionTopicMapping.required.is_(True),
        OfficialMaterialVersion.course_id == course_id, OfficialMaterialVersion.subject_id == subject_id,
        OfficialMaterialVersion.kind == "past_paper", OfficialMaterialVersion.status == "published",
        OfficialQuestionVersion.mapping_status == "confirmed",
    ))) if topic_ids else set()
    return {"courseId": course_id, "subjectId": subject_id,
            "topics": [{"topicRef": topic.public_ref, "code": topic.code, "title": topic.title,
                        "group": group.title, "flashcardsReleased": topic.id in decks,
                        "retrievalChecked": topic.id in retrieval, "publishedQuestionMapped": topic.id in mapped}
                       for topic, group in topics]}


@router.post("/admin/course-subjects/{course_id}/{subject_id}", status_code=204)
def offer_subject(course_id: str, subject_id: str,
                  principal: Annotated[Principal, Depends(require_csrf_roles("admin"))],
                  db: Annotated[Session, Depends(get_db)]):
    if not course_enrolment.enabled() or course_id not in course_enrolment.COURSES or not db.get(Subject, subject_id):
        raise DomainError("invalid_course_subject", "Choose a course and available subject.", 422)
    result = db.execute(insert(CourseSubject).values(course_id=course_id, subject_id=subject_id)
                        .on_conflict_do_nothing())
    if result.rowcount:
        db.add(AuditEvent(actor_id=principal.user.id, action="course.subject_offered",
                          target_type="course", target_id=course_id, event_data={"subjectId": subject_id}))
    db.commit()


@router.get("/admin/curriculum-plans/{subject_id}", response_model=CurriculumPlanResponse)
def read_curriculum_plan(subject_id: str, _principal: Annotated[Principal, Depends(require_roles("admin"))], db: Annotated[Session, Depends(get_db)]):
    return get_plan(db, subject_id)


@router.post("/admin/curriculum-plans/{subject_id}", response_model=CurriculumPlanResponse)
def write_curriculum_plan(subject_id: str, payload: SavePlanRequest, principal: Annotated[Principal, Depends(require_csrf_roles("admin"))], db: Annotated[Session, Depends(get_db)]):
    return save_plan(db, principal, subject_id, payload)


@router.post("/admin/curriculum-plans/{subject_id}/draft", response_model=CurriculumPlanResponse)
def start_curriculum_plan_draft(subject_id: str, principal: Annotated[Principal, Depends(require_csrf_roles("admin"))], db: Annotated[Session, Depends(get_db)]):
    return create_next_draft(db, principal, subject_id)


@router.post("/admin/curriculum-plans/{subject_id}/publish", response_model=CurriculumPlanResponse)
def publish_curriculum_plan(subject_id: str, payload: PublishPlanRequest, principal: Annotated[Principal, Depends(require_csrf_roles("admin"))], db: Annotated[Session, Depends(get_db)]):
    return publish_plan(db, principal, subject_id, payload)


@router.get("/student/course-topics", response_model=CoverageDiagnosticResponse)
def student_course_topics(subjectId: str,
                          principal: Annotated[Principal, Depends(require_roles("student"))],
                          db: Annotated[Session, Depends(get_db)]):
    return student_coverage(db, principal.user.id, subjectId)


@router.get("/admin/students/{student_id}/coverage", response_model=CoverageDiagnosticResponse)
def read_student_coverage(student_id: uuid.UUID, subjectId: str, _principal: Annotated[Principal, Depends(require_roles("admin"))], db: Annotated[Session, Depends(get_db)]):
    return student_coverage(db, student_id, subjectId)


@router.get("/admin/students/{student_id}/question-pool", response_model=QuestionPoolDiagnosticResponse)
def read_question_pool(
    student_id: uuid.UUID, subjectId: str,
    _principal: Annotated[Principal, Depends(require_roles("admin"))],
    db: Annotated[Session, Depends(get_db)],
    questionCount: Annotated[int, Query(ge=0, le=500)] = 0,
    marks: Annotated[int, Query(ge=0, le=10000)] = 0,
):
    return question_pool_diagnostic(db, student_id, subjectId, questionCount, marks)
