"""Browse released exam metadata and start an exact practice item."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from app.errors import DomainError
from app.models import Assessment, StudentProfile, TutorQuestionSet, TutorSession
from app.services import tutor_past_papers as papers, tutor_question_sets as sets, tutor_sessions, guided_rewards


def catalog(db, settings, principal, subject_id):
    papers.require_subject_access(db, settings, principal, subject_id)
    choices = tutor_sessions.options(db, principal.user.id, settings)
    subject = next((item for item in choices.subjects if item.id == subject_id), None)
    if not subject:
        return []
    refs = {topic.topicRef for topic in subject.topics}
    # Browse only metadata. Starting an item revalidates current source evidence
    # and access against the exact release before exposing question wording.
    releases = papers.selection_pool(papers._iter_eligible(
        db, principal.user.id, subject_id, topic_refs=refs, validate_sources=False,
    ))
    identities = guided_rewards.identities(db, releases)
    progress = guided_rewards.stats(db, principal.user.id, {release.question_id for release in releases})
    return [{
        **progress.get(identities[release.id], {'attemptCount': 0, 'averageStars': None}),
        'releaseId': str(release.id),
        'paperId': release.snapshot['paperId'],
        'paperTitle': release.snapshot['paperTitle'],
        'questionLabel': papers.question_label(release.snapshot['number'], release.part_label),
        'marks': release.snapshot['part']['marks'],
        'topicRefs': release.snapshot['part']['topicRefs'],
    } for release in releases]


def active_session(db, student_id, *, lock=False):
    query = select(TutorSession).where(
        TutorSession.student_id == student_id, TutorSession.channel == "guided", TutorSession.status == "active",
    )
    return db.scalar(query.with_for_update() if lock else query)


def session_info(session):
    return {"sessionRef": session.public_ref, "subjectId": session.subject_id} if session else None


def start_session(db, settings, principal, payload):
    papers.require_subject_access(db, settings, principal, payload.subjectId)
    db.get(StudentProfile, principal.user.id, with_for_update=True)
    replay = db.scalar(select(TutorSession).where(
        TutorSession.student_id == principal.user.id, TutorSession.channel == "guided",
        TutorSession.start_request_key == payload.requestKey,
    ))
    if replay:
        if replay.subject_id != payload.subjectId or replay.status != "active":
            raise DomainError("practice_session_changed", "The Practice session has changed. Reload Practice.", 409)
        return session_info(replay)
    current = active_session(db, principal.user.id, lock=True)
    if current and current.subject_id == payload.subjectId:
        return session_info(current)
    if current:
        active = sets.latest(db, current)
        if active and active.status == "active":
            raise DomainError("practice_set_active", "Complete or stop the current Practice question before changing subjects.", 409)
    choice = next((subject for subject in tutor_sessions.options(db, principal.user.id, settings).subjects
                   if subject.id == payload.subjectId), None)
    if not choice or not choice.topics:
        raise DomainError("practice_coverage_not_ready", "No released topics are available for this subject.", 409)
    topic = tutor_sessions._eligible_topic(db, principal.user.id, payload.subjectId, choice.topics[0].topicRef)
    if current:
        current.status = "ended"
        current.ended_at = datetime.now(timezone.utc)
        db.flush()
    session = TutorSession(
        public_ref=f"practice_{uuid.uuid4().hex}", student_id=principal.user.id,
        subject_id=payload.subjectId, active_topic_id=topic.id, channel="guided",
        chat_scope="subject", start_request_key=payload.requestKey,
    )
    db.add(session)
    db.commit()
    return session_info(session)



def start(db, settings, principal, session_ref, payload):
    session = tutor_sessions._owned_session(db, principal.user.id, session_ref, lock=True, channel="guided")
    tutor_sessions._require_active(session)
    papers.require_access(db, settings, principal, session)
    replay = db.scalar(select(TutorQuestionSet).where(
        TutorQuestionSet.session_id == session.id, TutorQuestionSet.request_key == payload.requestKey))
    if replay:
        if not replay.provenance.get('guidedPractice') or replay.items[0].get('releaseId') != str(payload.releaseId):
            raise DomainError('practice_request_conflict', 'That request already started a different question.', 409)
        sets._check(db, settings, principal, session, replay)
        return sets._state(replay)
    previous = sets.latest(db, session)
    if previous and previous.status == 'active':
        raise DomainError('practice_set_active', 'Finish or stop your current Tutor practice before opening another question.', 409)
    if db.scalar(select(Assessment.id).where(
            Assessment.student_id == principal.user.id, Assessment.status == 'active',
            Assessment.mode.in_(['mock', 'official_paper']),
            Assessment.ends_at > datetime.now(timezone.utc)).limit(1)):
        raise DomainError('practice_answer_pending', 'Finish or stop your active assessment before opening another question.', 409)
    options = tutor_sessions.options(db, principal.user.id, settings)
    subject = next((item for item in options.subjects if item.id == session.subject_id), None)
    topics = {topic.topicRef: topic.title for topic in subject.topics} if subject else {}
    releases = papers.eligible(db, principal.user.id, session.subject_id,
        release_ids=(payload.releaseId,), topic_refs=set(topics))
    if not releases:
        raise DomainError('practice_question_unavailable', 'This question is no longer released for you. Refresh the question list.', 409)
    release = releases[0]
    refs = release.snapshot['part']['topicRefs']
    item = sets._official_item(release, session, db)
    item['practiceIdentity'] = guided_rewards.identities(db, releases)[release.id]
    row = TutorQuestionSet(
        public_ref=f'tutor_set_{uuid.uuid4().hex}', session_id=session.id,
        student_id=principal.user.id, request_key=payload.requestKey,
        source_kind='official', requested_count=1, position=0, topic_refs=refs,
        items=[item],
        provenance={'guidedPractice': True, 'topicTitles': [topics[ref] for ref in refs]},
        created_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return sets._state(row)
