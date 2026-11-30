"""Independent subject teaching attached to a served Practice question."""
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.errors import DomainError
from app.models import TutorQuestionSet, TutorSession, TutorTurn
from app.permissions import require_csrf_roles, require_roles
from app.schemas.tutor_agent import TutorAgentTurnRequest, TutorAgentTurnResponse
from app.security import Principal
from app.services import tutor_agent, tutor_question_sets, tutor_sessions
from app.services.assessment_access import TutorCapability, require_tutor_access

router = APIRouter(prefix="/practice/tutor", tags=["practice tutor"])
DB = Annotated[Session, Depends(get_db)]
Config = Annotated[Settings, Depends(get_settings)]
Student = Annotated[Principal, Depends(require_roles("student"))]
StudentWrite = Annotated[Principal, Depends(require_csrf_roles("student"))]


class Message(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    requestKey: str = Field(min_length=8, max_length=90)


def conversation(db, student_id, set_ref):
    return db.scalar(select(TutorSession).where(
        TutorSession.student_id == student_id, TutorSession.channel == "practice_tutor",
        TutorSession.start_request_key == set_ref,
    ))


def turns(db, session):
    if not session:
        return []
    recent = db.scalars(select(TutorTurn).where(
        TutorTurn.session_id == session.id, TutorTurn.purged_at.is_(None),
    ).order_by(TutorTurn.sequence.desc()).limit(100)).all()
    return [{"ref": turn.public_ref, "role": turn.role, "content": turn.content,
             "reply": turn.response_data if turn.role == "assistant" else None}
            for turn in reversed(recent)]


def occurrence(db, settings, principal, set_ref, *, lock=False):
    stmt = select(TutorQuestionSet, TutorSession).join(TutorSession).where(
        TutorQuestionSet.public_ref == set_ref, TutorQuestionSet.student_id == principal.user.id,
        TutorSession.student_id == principal.user.id, TutorSession.channel == "guided",
    )
    result = db.execute(stmt.with_for_update(of=TutorQuestionSet) if lock else stmt).one_or_none()
    if result is None or not result[0].provenance.get("guidedPractice"):
        raise DomainError("practice_tutor_question_missing", "Practice question not found.", 404)
    row, practice = result
    tutor_question_sets._check(db, settings, principal, practice, row)
    require_tutor_access(db, settings, principal.user.id, TutorCapability.TEXT, practice.subject_id, "tutor_text")
    require_tutor_access(db, settings, principal.user.id, TutorCapability.TOOLS, practice.subject_id, "tutor_tools")
    return row, practice


@router.get("/{set_ref}")
def history(set_ref: str, db: DB, settings: Config, principal: Student):
    occurrence(db, settings, principal, set_ref)
    return {"turns": turns(db, conversation(db, principal.user.id, set_ref))}


@router.post("/{set_ref}/turns", response_model=TutorAgentTurnResponse)
def send(set_ref: str, payload: Message, db: DB, settings: Config, principal: StudentWrite):
    row, practice = occurrence(db, settings, principal, set_ref, lock=True)
    if row.status != "active" or practice.status != "active":
        raise DomainError("practice_tutor_question_ended", "This Practice question has ended.", 409)
    session = conversation(db, principal.user.id, set_ref)
    if not session:
        option = next((item for item in tutor_sessions.options(db, principal.user.id, settings).subjects
                       if item.id == practice.subject_id), None)
        eligible = {topic.topicRef for topic in option.topics} if option else set()
        focus = next((ref for ref in row.topic_refs if ref in eligible), None)
        if not focus:
            raise DomainError("practice_tutor_topic_missing", "This question has no eligible Tutor topic.", 409)
        topic = tutor_sessions._eligible_topic(db, principal.user.id, practice.subject_id, focus)
        session = TutorSession(
            public_ref=f"practice_tutor_{uuid.uuid4().hex}", student_id=principal.user.id,
            subject_id=practice.subject_id, active_topic_id=topic.id, channel="practice_tutor",
            chat_scope="subject", start_request_key=set_ref,
        )
        db.add(session)
        db.flush()
    item = row.items[0]
    focus = {"prompt": item["prompt"][:3500], "stem": item.get("sharedStem", "")[:2500],
             "topics": row.provenance.get("topicTitles", []), "visuals": [v["alt"] for v in item.get("assets", [])]}
    return tutor_agent.complete_turn(db, settings, principal, session.public_ref,
        TutorAgentTurnRequest(message=payload.message, requestKey=payload.requestKey),
        channel="practice_tutor", practice_question=focus)
