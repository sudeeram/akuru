import uuid
from datetime import datetime, timezone
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, TutorTextPilotScope
from app.errors import DomainError
from app.models import Assessment, StudentTutorPilot, TextbookTopic, TextbookTopicContentVersion
from app.schemas.assessments import AssessmentMode
from app.services.tutor_release import effective_settings
from app.services import course_enrolment, student_rollout


class TutorCapability(StrEnum):
    TEXT = "text"
    VOICE = "voice"
    TOOLS = "tools"


FORMAL_ASSESSMENT_KINDS = frozenset(
    {AssessmentMode.OFFICIAL_PAPER.value, AssessmentMode.MOCK.value}
)
KNOWN_ASSESSMENT_KINDS = frozenset(mode.value for mode in AssessmentMode)


def is_formal_assessment(mode: str) -> bool:
    _validate_mode(mode)
    return mode in FORMAL_ASSESSMENT_KINDS


def require_practice_assistance(mode: str, *, assistance: str = "Hints") -> None:
    """Fail closed when an assessment-mode aid is requested outside practice."""
    _validate_mode(mode)
    if mode != AssessmentMode.PRACTICE.value:
        existing_hint = assistance == "Hints"
        raise DomainError(
            "hints_disabled" if existing_hint else "assistance_disabled_during_formal_assessment",
            "Hints are unavailable during mock and official papers."
            if existing_hint
            else f"{assistance} are available during practice only.",
            403,
        )


def active_formal_assessment(db: Session, student_id: uuid.UUID) -> Assessment | None:
    """Return the student's live formal assessment, ignoring elapsed active rows."""
    now = datetime.now(timezone.utc)
    return db.scalar(
        select(Assessment).where(
            Assessment.student_id == student_id,
            Assessment.status == "active",
            Assessment.ends_at > now,
            Assessment.mode.in_(FORMAL_ASSESSMENT_KINDS),
        )
    )


def tutor_feature_enabled(settings: Settings, capability: TutorCapability) -> bool:
    return {
        TutorCapability.TEXT: settings.tutor_text_enabled,
        TutorCapability.VOICE: settings.tutor_voice_enabled,
        TutorCapability.TOOLS: settings.tutor_tools_enabled,
    }[capability]


PILOT_WORKFLOWS = frozenset({
    "tutor_text", "tutor_tools", "tutor_learner_context", "tutor_sources", "tutor_visuals",
})


def tutor_pilot_scopes(settings: Settings) -> tuple[TutorTextPilotScope, ...]:
    pilot = settings.tutor_text_pilot
    return (pilot, *pilot.additional_scopes) if pilot else ()


def tutor_pilot_scope(settings: Settings, student_id: uuid.UUID,
                      subject_id: str | None = None, topic_id: uuid.UUID | None = None) -> TutorTextPilotScope | None:
    return next((scope for scope in tutor_pilot_scopes(settings)
                 if scope.student_id == student_id
                 and (subject_id is None or scope.subject_id == subject_id)
                 and (topic_id is None or scope.topic_id == topic_id)), None)


def tutor_pilot_allowed(settings: Settings, student_id: uuid.UUID, workflow: str,
                        subject_id: str | None = None, topic_id: uuid.UUID | None = None,
                        model: str | None = None, prompt_version: str | None = None) -> bool:
    pilot = settings.tutor_text_pilot
    extra_enabled = bool(settings.tutor_supplementary_enabled and pilot
                         and pilot.supplementary_prompt_version and pilot.supplementary_evidence_sha256)
    permitted_workflows = PILOT_WORKFLOWS | ({"tutor_supplementary"} if extra_enabled else set())
    permitted_prompts = {pilot.prompt_version} if pilot else set()
    if extra_enabled: permitted_prompts.add(pilot.supplementary_prompt_version)
    return bool(pilot and (pilot.mode == "standing" or (pilot.expires_at is not None and pilot.expires_at > datetime.now(timezone.utc)))
        and tutor_pilot_scope(settings, student_id, subject_id, topic_id) is not None
        and workflow in permitted_workflows
        and (model is None or model == pilot.model)
        and (prompt_version is None or prompt_version in permitted_prompts))


def require_tutor_access(
    db: Session,
    settings: Settings,
    student_id: uuid.UUID,
    capability: TutorCapability,
    subject_id: str | None = None,
    workflow: str | None = None,
    *, topic_id: uuid.UUID | None = None, model: str | None = None,
    prompt_version: str | None = None,
) -> None:
    """Authorize a tutor capability and block all help during a live formal attempt."""
    student_rollout.require(db, student_id, f"tutor_{capability.value}")
    if not tutor_feature_enabled(settings, capability):
        raise DomainError(
            "tutor_feature_disabled",
            f"AKURU Tutor {capability.value} is not enabled.",
            403,
        )
    if active_formal_assessment(db, student_id):
        raise DomainError(
            "tutor_disabled_during_formal_assessment",
            "AKURU Tutor is unavailable while a formal assessment is active.",
            403,
        )
    if topic_id is not None and course_enrolment.enabled():
        topic = db.get(TextbookTopic, topic_id)
        if not topic or not course_enrolment.can_access(db, student_id, topic.course_id, topic.subject_id):
            raise DomainError("tutor_topic_not_eligible", "This topic is outside your course enrolment.", 403)
    override = db.get(StudentTutorPilot, student_id)
    if override is not None:
        if (override.expires_at is None or override.expires_at <= datetime.now(timezone.utc)
                or capability == TutorCapability.VOICE):
            raise DomainError("tutor_pilot_restricted",
                              "This student does not have an active Tutor grant for this tool.", 403)
        settings = effective_settings(settings, student_id, override)
    release_workflow = workflow or f"tutor_{capability.value}"
    if settings.tutor_text_pilot:
        # While this controlled pilot is configured it is the entire audience,
        # even if an older broad release exists. Never permit voice or new tools.
        if not tutor_pilot_allowed(settings, student_id, release_workflow,
                                   subject_id, topic_id, model, prompt_version):
            raise DomainError("tutor_pilot_restricted",
                "This Tutor pilot is limited to its approved students, topics, model and teaching tools.", 403)
        if topic_id is not None:
            scope = tutor_pilot_scope(settings, student_id, subject_id, topic_id)
            version = db.get(TextbookTopicContentVersion, scope.topic_content_version_id)
            if not version or version.topic_id != topic_id or version.status != "published":
                raise DomainError("tutor_pilot_content_changed",
                    "This topic has changed since the Tutor pilot was validated. Ask the Admin to revalidate the pilot.", 403)
        return
    if settings.tutor_release_gates_required and subject_id:
        from app.services.evaluations import tutor_feature_allowed
        release_workflow = workflow or f"tutor_{capability.value}"
        allowed, reason = tutor_feature_allowed(db, subject_id, release_workflow, model, prompt_version)
        if not allowed:
            raise DomainError("tutor_release_blocked", reason, 403)


def tutor_capabilities(db: Session, settings: Settings, student_id: uuid.UUID) -> dict:
    formal = active_formal_assessment(db, student_id)
    pilot_blocked = bool(settings.tutor_text_pilot and not tutor_pilot_allowed(settings, student_id, "tutor_text"))
    override = db.get(StudentTutorPilot, student_id)
    if override is not None:
        effective = effective_settings(settings, student_id, override)
        pilot_blocked = (override.expires_at is None or override.expires_at <= datetime.now(timezone.utc)
                         or bool(effective.tutor_text_pilot and not tutor_pilot_allowed(effective, student_id, "tutor_text")))
    blocked = formal is not None or pilot_blocked
    reason = "formal_assessment_active" if formal else "tutor_pilot_restricted" if pilot_blocked else None
    return {
        "textEnabled": settings.tutor_text_enabled and not blocked and student_rollout.allowed(db, student_id, "tutor_text"),
        "voiceEnabled": settings.tutor_voice_enabled and not blocked and settings.tutor_text_pilot is None and override is None and student_rollout.allowed(db, student_id, "tutor_voice"),
        "toolsEnabled": settings.tutor_tools_enabled and not blocked and student_rollout.allowed(db, student_id, "tutor_tools"),
        "blockedReason": reason,
    }


def _validate_mode(mode: str) -> None:
    if mode not in KNOWN_ASSESSMENT_KINDS:
        raise DomainError(
            "unknown_assessment_mode",
            "The assessment mode is not recognized; learning assistance is disabled.",
            409,
        )
