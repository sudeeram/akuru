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


def test_admin_student_rows_show_release_mode_expiry_and_unlisted_students(monkeypatch):
    from types import SimpleNamespace

    from app.services import portal

    student, other = uuid4(), uuid4()
    expiry = datetime.now(timezone.utc) - timedelta(days=1)
    grant = dict(student_id=student, subject_id='biology', topic_id=uuid4(),
                 topic_content_version_id=uuid4(), evidence_sha256='a' * 64,
                 model='example-model', prompt_version='1.0')
    settings = Settings(database_password='test',
                        tutor_text_pilot=TutorTextPilot(**grant, expires_at=expiry))
    monkeypatch.setattr(portal, 'get_settings', lambda: settings)

    def user(user_id):
        return SimpleNamespace(id=user_id, username='student', display_name='Student',
                               public_ref='student-ref', last_login_at=None)

    profile = SimpleNamespace(parent_id=uuid4(), avatar_config=None, course_id="igcse")
    repository = SimpleNamespace(
        visible_students=lambda *_: [(user(student), profile), (user(other), profile)],
        progression=lambda _: [], subject_ids=lambda _: [],
    )
    monkeypatch.setattr(portal, 'StudentRepository', lambda _: repository)
    principal = SimpleNamespace(user=SimpleNamespace(id=uuid4(), role='admin', must_change_password=False))
    db = SimpleNamespace(scalars=lambda _: [])
    rows = portal.student_rows(db, principal)
    assert rows[0]['tutorRelease'] == {'mode': 'pilot', 'expiresAt': expiry.isoformat(), 'expired': True}
    assert rows[1]['tutorRelease']['mode'] == 'none'
    settings.tutor_text_pilot = TutorTextPilot(**grant, mode='standing')
    assert portal.student_rows(db, principal)[0]['tutorRelease'] == {
        'mode': 'standing', 'expiresAt': None, 'expired': False,
    }
    principal.user.role = 'parent'
    assert all('tutorRelease' not in row for row in portal.student_rows(db, principal))


from test_auth_integration import auth_client  # noqa: E402,F401


@pytest.mark.integration
def test_admin_can_set_extend_and_remove_student_pilot(auth_client):
    client, username, password = auth_client
    login = client.post('/api/v1/auth/login', json={'username': username, 'password': password}).json()
    headers = {'X-CSRF-Token': login['csrfToken']}
    name = 'pilot-' + uuid4().hex[:12]
    parent = client.post('/api/v1/admin/accounts', headers=headers, json={
        'username': name, 'name': 'Pilot Parent', 'password': 'secure temporary password', 'role': 'parent',
    }).json()
    student = client.post('/api/v1/admin/accounts', headers=headers, json={
        'username': 'child-' + name, 'name': 'Pilot Student', 'password': 'secure temporary password',
        'role': 'student', 'parentId': parent['id'], 'level': 'iGCSE', 'grade': 'Grade 10',
        'term': 'Term1', 'progression': ['Grade 10|Term1'], 'subjects': ['biology'],
    })
    assert student.status_code == 201, student.text
    ref = student.json()['publicRef']
    route = f'/api/v1/admin/accounts/{ref}/tutor-release'
    assert client.post(route, json={'mode': 'none'}).status_code == 403
    assert client.post(route, headers=headers, json={'mode': 'pilot'}).status_code == 422
    for days in (2, 7):
        expiry = datetime.now(timezone.utc) + timedelta(days=days)
        updated = client.post(route, headers=headers, json={'mode': 'pilot', 'expiresAt': expiry.isoformat()})
        assert updated.status_code == 200, updated.text
        assert updated.json()['mode'] == 'pilot'
        assert datetime.fromisoformat(updated.json()['expiresAt']) == expiry
    row = next(row for row in client.get('/api/v1/state').json()['students'] if row['accountRef'] == ref)
    assert row['tutorRelease']['mode'] == 'pilot'
    removed = client.post(route, headers=headers, json={'mode': 'none'})
    assert removed.status_code == 200 and removed.json()['mode'] == 'none'
    row = next(row for row in client.get('/api/v1/state').json()['students'] if row['accountRef'] == ref)
    assert row['tutorRelease']['mode'] == 'none'
