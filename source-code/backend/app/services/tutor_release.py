"""Per-student pilot overrides for Tutor access and Admin account display."""
from datetime import datetime, timezone

from sqlalchemy import select

from app.config import TutorTextPilot, TutorTextPilotScope
from app.errors import DomainError
from app.models import AuditEvent, StudentTutorPilot, User


def configured_scopes(release):
    return (release, *release.additional_scopes) if release else ()


def summary(release, student_id, override, now):
    if override is not None:
        expiry = override.expires_at
        mode = 'pilot' if expiry else 'none'
    elif any(scope.student_id == student_id for scope in configured_scopes(release)):
        expiry, mode = release.expires_at, release.mode
    else:
        return {'mode': 'none'}
    return {'mode': mode, 'expiresAt': expiry.isoformat() if expiry else None,
            'expired': bool(expiry and expiry <= now)}


def effective_settings(settings, student_id, override):
    """Reuse the evidence and version pins of the configured subject/topic release."""
    release = settings.tutor_text_pilot
    if not release or override is None or override.expires_at is None:
        return settings
    scopes = configured_scopes(release)
    own_scopes = [scope for scope in scopes if scope.student_id == student_id]
    available = {(scope.subject_id, scope.topic_id): scope for scope in (own_scopes or scopes)}
    copied = [
        TutorTextPilotScope(student_id=student_id, subject_id=scope.subject_id, topic_id=scope.topic_id,
                            topic_content_version_id=scope.topic_content_version_id,
                            evidence_sha256=scope.evidence_sha256)
        for scope in available.values()
    ]
    first, *additional = copied
    pilot = TutorTextPilot(
        **first.model_dump(), additional_scopes=additional, model=release.model,
        prompt_version=release.prompt_version, supplementary_prompt_version=release.supplementary_prompt_version,
        supplementary_evidence_sha256=release.supplementary_evidence_sha256,
        mode='pilot', expires_at=override.expires_at,
    )
    return settings.model_copy(update={'tutor_text_pilot': pilot})


def update(db, principal, account_ref, payload, settings):
    user = db.scalar(select(User).where(User.public_ref == account_ref, User.role == 'student',
                                        User.is_active.is_(True)).with_for_update())
    if not user:
        raise DomainError('student_not_found', 'Choose an active student account.', 404)
    now = datetime.now(timezone.utc)
    expiry = payload.expiresAt
    if expiry and expiry <= now:
        raise DomainError('tutor_pilot_expiry_past', 'Enter an expiry in the future.', 422)
    row = db.get(StudentTutorPilot, user.id)
    previous = summary(settings.tutor_text_pilot, user.id, row, now)
    if row is None:
        row = StudentTutorPilot(student_id=user.id)
        db.add(row)
    row.expires_at = expiry
    current = summary(settings.tutor_text_pilot, user.id, row, now)
    if previous != current:
        db.add(AuditEvent(actor_id=principal.user.id, action='account.tutor_release_changed',
                          target_type='user', target_id=user.public_ref,
                          event_data={'before': previous, 'after': current}))
    db.commit()
    return current
