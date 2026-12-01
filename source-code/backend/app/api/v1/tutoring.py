import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.permissions import require_csrf_roles, require_roles
from app.schemas.tutor_profiles import (
    TutorAdminPresetsResponse,
    TutorOptionsResponse,
    TutorPresetUpdate,
    TutorProfileInput,
    TutorProfileListResponse,
    TutorProfileResponse,
)
from app.schemas.tutoring import TutorCapabilitiesResponse
from app.schemas.tutor_sessions import (
    TutorEndSessionRequest, TutorSessionListResponse, TutorSessionOptionsResponse,
    TutorSessionResponse, TutorSessionStartRequest, TutorSwitchProfileRequest,
    TutorSwitchTopicRequest, TutorTurnCreateRequest,
)
from app.schemas.tutor_context import LearnerContextRequest, LearnerContextResponse
from app.schemas.tutor_recommendations import NextTopicRequest, NextTopicResponse
from app.schemas.tutor_sources import TutorCitation, TutorCitationContextResponse, TutorSourceSearchRequest, TutorSourceSearchResponse
from app.schemas.tutor_question_sets import GuidedPracticeSessionResponse, GuidedPracticeSessionStart
from app.schemas.tutor_agent import TutorAgentTurnRequest, TutorAgentTurnResponse
from app.schemas.tutor_practice import (TutorPracticeAction, TutorPracticeAnswer, TutorPracticeResponse,
                                        TutorPracticeStart, TutorSignalListResponse)
from app.schemas.tutor_quotas import (AdminQuotaListResponse, AdminQuotaUpdate, QuotaAuditResponse,
                                      StudentQuotaResponse)
from app.schemas.tutor_history import (PurgePreviewResponse, PurgeRequest, PurgeResultResponse,
    SafetyEventListResponse, SafetyEventResponse, SafetyReviewRequest, SupportAccessRequest,
    SupportTranscriptResponse, TutorSummaryListResponse)
from app.schemas.tutor_realtime import (
    RealtimeConnectionStateRequest,
    RealtimeConnectionStateResponse,
    RealtimeCredentialRequest,
    RealtimeCredentialResponse,
    RealtimeTranscriptTurnRequest,
    RealtimeTranscriptTurnResponse,
)
from app.security import Principal
from app.services.assessment_access import tutor_capabilities
from app.services import tutor_agent, tutor_context, tutor_history, tutor_practice, tutor_profiles, tutor_quotas, tutor_realtime, tutor_recommendations, tutor_sessions, tutor_sources
from app.storage.base import ObjectStorage
from app.storage.factory import get_storage


router = APIRouter(prefix="/tutoring", tags=["tutoring"])


@router.post("/sessions/{session_ref}/realtime-credential", response_model=RealtimeCredentialResponse)
def realtime_credential(session_ref: str, payload: RealtimeCredentialRequest,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    settings: Annotated[Settings, Depends(get_settings)], db: Annotated[Session, Depends(get_db)]):
    return tutor_realtime.create_credential(db, settings, principal, session_ref, payload)


@router.post("/realtime/{connection_ref}/state", response_model=RealtimeConnectionStateResponse)
def realtime_state(connection_ref: str, payload: RealtimeConnectionStateRequest,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    settings: Annotated[Settings, Depends(get_settings)], db: Annotated[Session, Depends(get_db)]):
    return tutor_realtime.update_state(db, settings, principal, connection_ref, payload.state, payload.failureCode)


@router.post("/realtime/{connection_ref}/turns", response_model=RealtimeTranscriptTurnResponse)
def realtime_transcript_turn(connection_ref: str, payload: RealtimeTranscriptTurnRequest,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    settings: Annotated[Settings, Depends(get_settings)], db: Annotated[Session, Depends(get_db)]):
    return tutor_realtime.save_turn(db, settings, principal, connection_ref, payload)


@router.get("/history/summaries", response_model=TutorSummaryListResponse)
def history_summaries(principal: Annotated[Principal, Depends(require_roles("parent", "admin"))], db: Annotated[Session, Depends(get_db)]):
    return tutor_history.summaries(db, principal)


@router.get("/history/safety-events", response_model=SafetyEventListResponse)
def history_safety(principal: Annotated[Principal, Depends(require_roles("parent", "admin"))], db: Annotated[Session, Depends(get_db)]):
    return tutor_history.safety_events(db, principal)


@router.post("/admin/safety-events/{event_ref}/review", response_model=SafetyEventResponse)
def review_safety(event_ref: str, payload: SafetyReviewRequest, principal: Annotated[Principal, Depends(require_csrf_roles("admin"))], db: Annotated[Session, Depends(get_db)]):
    return tutor_history.review_safety(db, principal, event_ref, payload.status, payload.note)


@router.post("/admin/transcripts/{session_ref}/support-access", response_model=SupportTranscriptResponse)
def support_access(session_ref: str, payload: SupportAccessRequest, principal: Annotated[Principal, Depends(require_csrf_roles("admin"))], db: Annotated[Session, Depends(get_db)]):
    return tutor_history.support_transcript(db, principal, session_ref, payload.reason)


@router.get("/admin/transcripts/purge-preview", response_model=PurgePreviewResponse)
def transcript_purge_preview(principal: Annotated[Principal, Depends(require_roles("admin"))], db: Annotated[Session, Depends(get_db)], olderThanDays: Annotated[int, Query(ge=1, le=3650)] = 365):
    return tutor_history.purge_preview(db, olderThanDays)


@router.post("/admin/transcripts/purge", response_model=PurgeResultResponse)
def transcript_purge(payload: PurgeRequest, principal: Annotated[Principal, Depends(require_csrf_roles("admin"))],
    db: Annotated[Session, Depends(get_db)], storage: Annotated[ObjectStorage, Depends(get_storage)]):
    return tutor_history.purge(db, principal, payload.olderThanDays, payload.reason, storage=storage)


@router.get("/quota", response_model=StudentQuotaResponse)
def quota_status(
    principal: Annotated[Principal, Depends(require_roles("student"))],
    db: Annotated[Session, Depends(get_db)],
):
    return tutor_quotas.student_status(db, principal)


@router.get("/admin/quotas", response_model=AdminQuotaListResponse)
def admin_quotas(
    _principal: Annotated[Principal, Depends(require_roles("admin"))],
    db: Annotated[Session, Depends(get_db)],
):
    return tutor_quotas.list_admin(db)


@router.post("/admin/quotas/{student_ref}", response_model=StudentQuotaResponse)
def update_admin_quota(
    student_ref: str, payload: AdminQuotaUpdate,
    principal: Annotated[Principal, Depends(require_csrf_roles("admin"))],
    db: Annotated[Session, Depends(get_db)],
):
    return tutor_quotas.update_admin(db, principal, student_ref, payload)


@router.get("/admin/quotas/{student_ref}/audit", response_model=QuotaAuditResponse)
def admin_quota_audit(
    student_ref: str, _principal: Annotated[Principal, Depends(require_roles("admin"))],
    db: Annotated[Session, Depends(get_db)],
):
    return tutor_quotas.audit_history(db, student_ref)


@router.get("/capabilities", response_model=TutorCapabilitiesResponse)
def capabilities(
    principal: Annotated[Principal, Depends(require_roles("student"))],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    return tutor_capabilities(db, settings, principal.user.id)


@router.get("/options", response_model=TutorOptionsResponse, response_model_exclude_none=True)
def profile_options(
    _principal: Annotated[Principal, Depends(require_roles("student", "parent", "admin"))],
    db: Annotated[Session, Depends(get_db)],
):
    return tutor_profiles.options(db)


@router.get("/session-options", response_model=TutorSessionOptionsResponse)
def session_options(
    settings: Annotated[Settings, Depends(get_settings)],
    principal: Annotated[Principal, Depends(require_roles("student"))],
    db: Annotated[Session, Depends(get_db)],
):
    return tutor_sessions.options(db, principal.user.id, settings)


@router.get("/sessions", response_model=TutorSessionListResponse)
def sessions(
    principal: Annotated[Principal, Depends(require_roles("student"))],
    db: Annotated[Session, Depends(get_db)],
):
    return tutor_sessions.list_sessions(db, principal.user.id)


@router.post("/sessions", response_model=TutorSessionResponse, status_code=201)
def start_session(
    payload: TutorSessionStartRequest,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    return tutor_sessions.start(db, settings, principal, payload)


@router.get("/sessions/{session_ref}", response_model=TutorSessionResponse)
def get_session(
    session_ref: str,
    principal: Annotated[Principal, Depends(require_roles("student"))],
    db: Annotated[Session, Depends(get_db)],
):
    return tutor_sessions.response(db, tutor_sessions._owned_session(db, principal.user.id, session_ref))


@router.post("/sessions/{session_ref}/turns", response_model=TutorSessionResponse)
def add_turn(
    session_ref: str, payload: TutorTurnCreateRequest,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
):
    return tutor_sessions.add_turn(db, settings, principal, session_ref, payload)


@router.post("/sessions/{session_ref}/learner-context", response_model=LearnerContextResponse)
def learner_context(
    session_ref: str, payload: LearnerContextRequest,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
):
    return tutor_context.build_and_log(db, settings, principal, session_ref, payload.requestKey)


@router.post("/sessions/{session_ref}/next-topic", response_model=NextTopicResponse)
def next_unit(
    session_ref: str, payload: NextTopicRequest,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
):
    return tutor_recommendations.recommend(
        db, settings, principal, session_ref, payload.subjectId, payload.requestKey
    )


@router.post("/sessions/{session_ref}/agent-turns", response_model=TutorAgentTurnResponse)
def agent_turn(
    session_ref: str, payload: TutorAgentTurnRequest,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
    storage: Annotated[ObjectStorage, Depends(get_storage)],
):
    return tutor_agent.complete_turn(db, settings, principal, session_ref, payload, storage=storage)


@router.get("/sessions/{session_ref}/media/{media_id}")
def tutor_media(
    session_ref: str, media_id: uuid.UUID,
    principal: Annotated[Principal, Depends(require_roles("student"))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
    storage: Annotated[ObjectStorage, Depends(get_storage)],
) -> Response:
    stored = tutor_agent.open_media(db, settings, principal, storage, session_ref, media_id)
    return Response(content=stored.content, media_type=stored.content_type,
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
                             "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})


@router.get("/sessions/{session_ref}/practice", response_model=TutorPracticeResponse | None)
def current_practice(
    session_ref: str, principal: Annotated[Principal, Depends(require_roles("student"))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
):
    return tutor_practice.current(db, settings, principal, session_ref)


@router.post("/sessions/{session_ref}/practice", response_model=TutorPracticeResponse, status_code=201)
def start_practice(
    session_ref: str, payload: TutorPracticeStart,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
):
    return tutor_practice.start(db, settings, principal, session_ref, payload.requestKey)


@router.post("/sessions/{session_ref}/practice/hint", response_model=TutorPracticeResponse)
def practice_hint(
    session_ref: str, payload: TutorPracticeAction,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
):
    return tutor_practice.hint(db, settings, principal, session_ref, payload.requestKey)


@router.post("/sessions/{session_ref}/practice/answer", response_model=TutorPracticeResponse)
def practice_answer(
    session_ref: str, payload: TutorPracticeAnswer,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
):
    return tutor_practice.answer(db, settings, principal, session_ref, payload.answer, payload.requestKey)


@router.post("/sessions/{session_ref}/practice/submit", response_model=TutorPracticeResponse)
def submit_practice(
    session_ref: str, payload: TutorPracticeAction,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
):
    return tutor_practice.submit(db, settings, principal, session_ref, payload.requestKey)


@router.get("/signals", response_model=TutorSignalListResponse)
def signals(
    principal: Annotated[Principal, Depends(require_roles("student", "parent", "admin"))],
    db: Annotated[Session, Depends(get_db)],
    studentId: Annotated[uuid.UUID | None, Query()] = None,
):
    return tutor_practice.list_signals(db, principal, studentId)


@router.post("/sessions/{session_ref}/sources/search", response_model=TutorSourceSearchResponse)
def search_sources(
    session_ref: str, payload: TutorSourceSearchRequest,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
):
    return tutor_sources.search(db, settings, principal, session_ref, payload.query,
                                payload.textbookEdition, payload.limit)


@router.get("/sessions/{session_ref}/sources/{citation_ref}", response_model=TutorCitation)
def citation(
    session_ref: str, citation_ref: str,
    principal: Annotated[Principal, Depends(require_roles("student"))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
):
    return tutor_sources.get_citation(db, settings, principal, session_ref, citation_ref)


@router.get("/sessions/{session_ref}/sources/{citation_ref}/context", response_model=TutorCitationContextResponse)
def citation_context(
    session_ref: str, citation_ref: str,
    principal: Annotated[Principal, Depends(require_roles("student"))],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    radius: Annotated[int, Query(ge=1, le=4)] = 2,
):
    return tutor_sources.nearby_context(db, settings, principal, session_ref, citation_ref, radius)


@router.get("/sessions/{session_ref}/sources/{citation_ref}/asset")
def citation_asset(
    session_ref: str, citation_ref: str,
    principal: Annotated[Principal, Depends(require_roles("student"))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
    storage: Annotated[ObjectStorage, Depends(get_storage)],
) -> Response:
    stored = tutor_sources.open_asset(db, settings, principal, storage, session_ref, citation_ref)
    return Response(content=stored.content, media_type=stored.content_type,
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.post("/sessions/{session_ref}/switch-profile", response_model=TutorSessionResponse)
def switch_profile(
    session_ref: str, payload: TutorSwitchProfileRequest,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
):
    return tutor_sessions.switch_profile(db, settings, principal, session_ref, payload)


@router.post("/sessions/{session_ref}/switch-topic", response_model=TutorSessionResponse)
def switch_topic(
    session_ref: str, payload: TutorSwitchTopicRequest,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
):
    return tutor_sessions.switch_topic(db, settings, principal, session_ref, payload)


@router.post("/sessions/{session_ref}/end", response_model=TutorSessionResponse)
def end_session(
    session_ref: str, payload: TutorEndSessionRequest,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
):
    return tutor_sessions.end(db, settings, principal, session_ref, payload)


@router.get("/profiles", response_model=TutorProfileListResponse)
def profiles(
    principal: Annotated[Principal, Depends(require_roles("student"))],
    db: Annotated[Session, Depends(get_db)],
):
    return tutor_profiles.list_for_student(db, principal.user.id)


@router.post("/profiles", response_model=TutorProfileResponse, status_code=201)
def create_profile(
    payload: TutorProfileInput,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    db: Annotated[Session, Depends(get_db)],
):
    return tutor_profiles.create(db, principal, payload)


@router.post("/profiles/{profile_ref}", response_model=TutorProfileResponse)
def update_profile(
    profile_ref: str,
    payload: TutorProfileInput,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    db: Annotated[Session, Depends(get_db)],
):
    return tutor_profiles.update(db, principal, profile_ref, payload)


@router.delete("/profiles/{profile_ref}", status_code=204)
def remove_profile(
    profile_ref: str,
    principal: Annotated[Principal, Depends(require_csrf_roles("student"))],
    db: Annotated[Session, Depends(get_db)],
):
    tutor_profiles.remove(db, principal, profile_ref)


@router.get("/students/{student_id}/profiles", response_model=TutorProfileListResponse)
def visible_profiles(
    student_id: uuid.UUID,
    principal: Annotated[Principal, Depends(require_roles("parent", "admin"))],
    db: Annotated[Session, Depends(get_db)],
):
    return tutor_profiles.list_visible_student(db, principal, student_id)


@router.get("/admin/presets", response_model=TutorAdminPresetsResponse)
def presets(
    _principal: Annotated[Principal, Depends(require_roles("admin"))],
    db: Annotated[Session, Depends(get_db)],
):
    return tutor_profiles.admin_presets(db)


@router.post("/admin/avatars/{code}", response_model=TutorAdminPresetsResponse)
def update_avatar(
    code: str,
    payload: TutorPresetUpdate,
    principal: Annotated[Principal, Depends(require_csrf_roles("admin"))],
    db: Annotated[Session, Depends(get_db)],
):
    return tutor_profiles.update_avatar(db, principal, code, payload)


@router.post("/admin/voices/{code}", response_model=TutorAdminPresetsResponse)
def update_voice(
    code: str,
    payload: TutorPresetUpdate,
    principal: Annotated[Principal, Depends(require_csrf_roles("admin"))],
    db: Annotated[Session, Depends(get_db)],
):
    return tutor_profiles.update_voice(db, principal, code, payload)


from app.schemas.tutor_past_papers import PastPaperChatState


@router.get("/sessions/{session_ref}/past-paper", response_model=PastPaperChatState | None)
def past_paper_current(session_ref: str, response: Response,
    principal: Annotated[Principal, Depends(require_roles("student"))],
    settings: Annotated[Settings, Depends(get_settings)], db: Annotated[Session, Depends(get_db)]):
    from app.services import tutor_past_papers
    session = tutor_sessions._owned_session(db, principal.user.id, session_ref)
    tutor_past_papers.require_access(db, settings, principal, session)
    response.headers["Cache-Control"] = "private, no-store"
    return tutor_past_papers.state(db, settings, principal, session)


@router.get("/sessions/{session_ref}/past-paper/assets/{asset_id}")
def past_paper_asset(session_ref: str, asset_id: uuid.UUID,
    principal: Annotated[Principal, Depends(require_roles("student"))],
    settings: Annotated[Settings, Depends(get_settings)], db: Annotated[Session, Depends(get_db)],
    storage: Annotated[ObjectStorage, Depends(get_storage)]):
    from app.services import tutor_past_papers
    session = tutor_sessions._owned_session(db, principal.user.id, session_ref)
    asset = tutor_past_papers.asset(db, settings, principal, session, asset_id)
    stored = storage.get(asset.object_key, asset.mime_type)
    return Response(content=stored.content, media_type=stored.content_type,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/sessions/{session_ref}/tools", response_model=dict[str, bool])
def session_tools(session_ref: str,
    principal: Annotated[Principal, Depends(require_roles("student"))],
    settings: Annotated[Settings, Depends(get_settings)], db: Annotated[Session, Depends(get_db)]):
    from app.services import tutor_chat_capabilities
    session = tutor_sources._session(db, settings, principal, session_ref)
    return tutor_chat_capabilities.available(db, settings, principal, session)


@router.get("/sessions/{session_ref}/approved-visuals/{asset_id}")
def approved_chat_visual(session_ref: str, asset_id: uuid.UUID,
    principal: Annotated[Principal, Depends(require_roles("student"))],
    settings: Annotated[Settings, Depends(get_settings)], db: Annotated[Session, Depends(get_db)],
    storage: Annotated[ObjectStorage, Depends(get_storage)]):
    from app.services import tutor_chat_visuals
    stored = tutor_chat_visuals.open_visual(db, settings, principal, storage, session_ref, asset_id)
    return Response(content=stored.content, media_type=stored.content_type,
        headers={"Cache-Control":"private, no-store", "X-Content-Type-Options":"nosniff"})


from app.schemas.tutor_question_sets import TutorQuestionSetState


from app.schemas.tutor_question_sets import GuidedPracticeCatalogItem, GuidedPracticeStart, GuidedWorkingSubmission


@router.get('/guided-practice/catalog', response_model=list[GuidedPracticeCatalogItem])
def guided_practice_catalog(subjectId: str,
    principal: Annotated[Principal, Depends(require_roles('student'))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)]):
    from app.services import guided_practice
    return guided_practice.catalog(db, settings, principal, subjectId)


@router.get('/guided-practice/papers')
def guided_practice_papers(subjectId: str,
    principal: Annotated[Principal, Depends(require_roles('student'))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)]):
    from app.services import guided_practice
    return guided_practice.paper_options(db, settings, principal, subjectId)


@router.get('/guided-practice/selection')
def guided_practice_selection(subjectId: str,
    principal: Annotated[Principal, Depends(require_roles('student'))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
    topicRef: Annotated[list[str] | None, Query(max_length=100)] = None,
    paperId: uuid.UUID | None = None,
    attempt: Literal['all', 'attempted', 'not-attempted'] = 'all',
    rating: Literal['any', 'below', 'above'] = 'any',
    stars: Annotated[float, Query(ge=0, le=5)] = 3,
    order: Literal['listed', 'random', 'marks-ascending', 'marks-descending'] = 'listed',
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    budget: Annotated[int | None, Query(ge=1, le=120)] = None,
):
    from app.services import guided_practice
    return guided_practice.selection(db, settings, principal, subjectId, topic_refs=topicRef or (),
        paper_id=paperId, attempt=attempt, rating=rating, stars=stars, order=order, page=page, budget=budget)


@router.get('/guided-practice/session', response_model=GuidedPracticeSessionResponse | None)
def guided_session(
    principal: Annotated[Principal, Depends(require_roles('student'))],
    db: Annotated[Session, Depends(get_db)],
):
    from app.services import guided_practice
    return guided_practice.session_info(guided_practice.active_session(db, principal.user.id))


@router.post('/guided-practice/session', response_model=GuidedPracticeSessionResponse, status_code=201)
def guided_session_start(payload: GuidedPracticeSessionStart,
    principal: Annotated[Principal, Depends(require_csrf_roles('student'))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
):
    from app.services import guided_practice
    return guided_practice.start_session(db, settings, principal, payload)


@router.post('/guided-practice/sessions/{session_ref}/agent-turns', response_model=TutorAgentTurnResponse)
def guided_agent_turn(session_ref: str, payload: TutorAgentTurnRequest,
    principal: Annotated[Principal, Depends(require_csrf_roles('student'))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
):
    return tutor_agent.complete_turn(db, settings, principal, session_ref, payload, channel="guided")


@router.post('/guided-practice/sessions/{session_ref}/question-set', response_model=TutorQuestionSetState, status_code=201)
def guided_practice_start(session_ref: str, payload: GuidedPracticeStart,
    principal: Annotated[Principal, Depends(require_csrf_roles('student'))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)]):
    from app.services import guided_practice
    return guided_practice.start(db, settings, principal, session_ref, payload)


@router.post('/guided-practice/sessions/{session_ref}/question-set/{set_ref}/answer-with-working',
             response_model=TutorAgentTurnResponse)
def guided_answer_with_working(session_ref: str, set_ref: str, payload: GuidedWorkingSubmission,
    principal: Annotated[Principal, Depends(require_csrf_roles('student'))],
    db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)],
    storage: Annotated[ObjectStorage, Depends(get_storage)]):
    turn = TutorAgentTurnRequest(message=f'My answer: {payload.answer.strip()}', requestKey=payload.requestKey,
                                 guidedSetRef=set_ref, teachingMode='guided_practice')
    return tutor_agent.complete_turn(db, settings, principal, session_ref, turn, working=payload, storage=storage, channel="guided")


@router.get('/guided-practice/sessions/{session_ref}/question-set/{set_ref}/working')
def guided_working_download(session_ref: str, set_ref: str,
    principal: Annotated[Principal, Depends(require_roles('student'))],
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[ObjectStorage, Depends(get_storage)]):
    from urllib.parse import quote
    from app.services import guided_working
    file, name = guided_working.download(db, storage, principal, session_ref, set_ref)
    return Response(content=file.content, media_type=file.content_type, headers={
        'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff',
        'Content-Disposition': "attachment; filename*=UTF-8''" + quote(name, safe=''),
    })


@router.get('/guided-practice/sessions/{session_ref}/question-set', response_model=TutorQuestionSetState | None)
def guided_question_set_state(session_ref: str,
    principal: Annotated[Principal, Depends(require_roles('student'))],
    settings: Annotated[Settings, Depends(get_settings)], db: Annotated[Session, Depends(get_db)]):
    from app.services import tutor_question_sets
    from app.services.tutor_past_papers import require_access
    session = tutor_sessions._owned_session(db, principal.user.id, session_ref, channel="guided")
    require_access(db, settings, principal, session)
    return tutor_question_sets.current(db, settings, principal, session)


def _reviewed_guided_question(db, settings, principal, session_ref, set_ref):
    from app.errors import DomainError
    from app.models import TutorQuestionSet
    from app.services import tutor_question_sets
    session = tutor_sessions._owned_session(db, principal.user.id, session_ref, channel="guided")
    row = db.scalar(select(TutorQuestionSet).where(
        TutorQuestionSet.session_id == session.id, TutorQuestionSet.student_id == principal.user.id,
        TutorQuestionSet.public_ref == set_ref, TutorQuestionSet.status == "completed",
    ))
    if not row or not row.provenance.get("guidedPractice") or len(row.items) != 1:
        raise DomainError("practice_question_not_found", "Previous Practice question not found.", 404)
    tutor_question_sets._check(db, settings, principal, session, row)
    return tutor_question_sets._state(row, position=0)


@router.get('/guided-practice/sessions/{session_ref}/question-set/{set_ref}/review',
            response_model=TutorQuestionSetState)
def review_guided_question(session_ref: str, set_ref: str,
    principal: Annotated[Principal, Depends(require_roles('student'))],
    settings: Annotated[Settings, Depends(get_settings)], db: Annotated[Session, Depends(get_db)]):
    state = _reviewed_guided_question(db, settings, principal, session_ref, set_ref)
    state = state.model_copy(deep=True)
    for key in ("assets", "answerAssets"):
        for visual in (state.question or {}).get(key, []):
            visual["url"] = visual["url"].replace("/question-set/assets/", f"/question-set/{set_ref}/review/assets/")
    return state


@router.get('/guided-practice/sessions/{session_ref}/question-set/{set_ref}/review/assets/{asset_id}')
def reviewed_guided_asset(session_ref: str, set_ref: str, asset_id: uuid.UUID,
    principal: Annotated[Principal, Depends(require_roles('student'))],
    settings: Annotated[Settings, Depends(get_settings)], db: Annotated[Session, Depends(get_db)],
    storage: Annotated[ObjectStorage, Depends(get_storage)]):
    from app.errors import DomainError
    from app.models import DocumentAsset
    state = _reviewed_guided_question(db, settings, principal, session_ref, set_ref)
    question = state.question or {}
    allowed = [*question.get("assets", []), *question.get("answerAssets", [])]
    asset = db.get(DocumentAsset, asset_id) if any(
        visual["url"].rsplit("/", 1)[-1] == str(asset_id) for visual in allowed) else None
    if asset is None:
        raise DomainError("practice_asset_missing", "Source not found.", 404)
    try:
        stored = storage.get(asset.object_key, asset.mime_type)
    except FileNotFoundError:
        raise DomainError("practice_asset_missing", "Source not found.", 404) from None
    return Response(content=stored.content, media_type=stored.content_type,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.get('/sessions/{session_ref}/question-set', response_model=TutorQuestionSetState | None)
def question_set_state(session_ref: str,
    principal: Annotated[Principal, Depends(require_roles('student'))],
    settings: Annotated[Settings, Depends(get_settings)], db: Annotated[Session, Depends(get_db)]):
    from app.services import tutor_question_sets
    session = tutor_sessions._owned_session(db, principal.user.id, session_ref)
    from app.services.tutor_past_papers import require_access
    require_access(db, settings, principal, session)
    return tutor_question_sets.current(db, settings, principal, session)


@router.get('/sessions/{session_ref}/question-set/assets/{asset_id}')
def question_set_asset(session_ref: str, asset_id: uuid.UUID,
    principal: Annotated[Principal, Depends(require_roles('student'))],
    settings: Annotated[Settings, Depends(get_settings)], db: Annotated[Session, Depends(get_db)],
    storage: Annotated[ObjectStorage, Depends(get_storage)]):
    return _question_set_asset(session_ref, asset_id, principal, settings, db, storage, "chat")


@router.get('/guided-practice/sessions/{session_ref}/question-set/assets/{asset_id}')
def guided_question_set_asset(session_ref: str, asset_id: uuid.UUID,
    principal: Annotated[Principal, Depends(require_roles('student'))],
    settings: Annotated[Settings, Depends(get_settings)], db: Annotated[Session, Depends(get_db)],
    storage: Annotated[ObjectStorage, Depends(get_storage)]):
    return _question_set_asset(session_ref, asset_id, principal, settings, db, storage, "guided")


def _question_set_asset(session_ref, asset_id, principal, settings, db, storage, channel):
    from app.services import tutor_question_sets
    session = tutor_sessions._owned_session(db, principal.user.id, session_ref, channel=channel)
    asset = tutor_question_sets.asset(db, settings, principal, session, asset_id)
    if not asset:
        from app.errors import DomainError
        raise DomainError('practice_asset_missing', 'Source not found.', 404)
    try:
        stored = storage.get(asset.object_key, asset.mime_type)
    except FileNotFoundError as exc:
        from app.errors import DomainError
        raise DomainError('practice_asset_missing', 'The reviewed visual file is unavailable.', 404) from exc
    return Response(content=stored.content, media_type=stored.content_type,
        headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})
