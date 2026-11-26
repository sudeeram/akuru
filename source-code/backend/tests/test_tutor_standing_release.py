from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.config import Settings, TutorTextPilot
from app.services.assessment_access import tutor_pilot_allowed


def test_standing_tutor_access_requires_explicit_mode_and_preserves_scope():
    scope = dict(student_id=uuid4(), subject_id='biology', topic_id=uuid4(),
                 topic_content_version_id=uuid4(), evidence_sha256='a' * 64,
                 model='example-model', prompt_version='1.0')
    with pytest.raises(ValidationError):
        TutorTextPilot(**scope)
    with pytest.raises(ValidationError):
        TutorTextPilot(**scope, mode='standing', expires_at=datetime.now(timezone.utc))
    expired = TutorTextPilot(**scope, expires_at=datetime.now(timezone.utc) - timedelta(days=1))
    settings = Settings(database_password='test', tutor_text_pilot=expired)
    student = scope['student_id']
    topic = scope['topic_id']
    assert not tutor_pilot_allowed(settings, student, 'tutor_text', 'biology', topic)
    settings.tutor_text_pilot = TutorTextPilot(**scope, mode='standing')
    assert tutor_pilot_allowed(settings, student, 'tutor_text', 'biology', topic,
                              model='example-model', prompt_version='1.0')
    assert not tutor_pilot_allowed(settings, uuid4(), 'tutor_text', 'biology', topic)
    assert not tutor_pilot_allowed(settings, student, 'tutor_text', 'biology', uuid4())
    assert not tutor_pilot_allowed(settings, student, 'tutor_voice', 'biology', topic)
    assert not tutor_pilot_allowed(settings, student, 'tutor_text', 'biology', topic,
                                  model='other-model')
