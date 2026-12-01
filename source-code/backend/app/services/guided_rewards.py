"""Question identity, private Guided Tutor results, and shareable lifetime XP."""

import hashlib
import json
import re
import unicodedata
from collections import Counter
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.models import GuidedPracticeAttempt, OfficialPaperReviewQuestion, TutorPaperRelease
from app.schemas.official_paper_reviews import QuestionTable
from app.services.question_tables import render


def reward(score, maximum):
    if score is None:
        return None, 10
    # Store half-star units as integers. Round up only after computing the ratio.
    half_stars = (10 * score + maximum - 1) // maximum
    xp = 10 + 20 * score
    return half_stars, xp


def _normalize(text):
    return ' '.join(unicodedata.normalize('NFC', text).replace('|', ' ').split())


def _original(display, raw, tables):
    if tables and display == render(raw, [QuestionTable.model_validate(t) for t in tables]):
        for table in tables:
            cells = ' '.join(cell for row in [table['headers'], *table['rows']] for cell in row)
            if Counter(_normalize(cells).split()) != Counter(_normalize(table['sourceText']).split()):
                return display  # A changed cell is a content change, not a layout-only revision.
        return raw
    return display


def _meaningful_visuals(identifiers, table_ids):
    return sorted(set(identifiers) - table_ids)


def identity(release, review_data=None, table_ids=frozenset()):
    """Bind ratings to wording and rubric, independent of review/presentation revisions."""
    snapshot = release.snapshot
    part = snapshot['part']
    shared = snapshot.get('sharedStem', '')
    wording = part['prompt']
    if review_data:
        shared = _original(shared, review_data.get('sharedStem', ''), review_data.get('sharedTables', []))
        live = next((p for p in review_data['parts'] if p['label'] == release.part_label), None)
        if live:
            wording = _original(wording, live['prompt'], live.get('contentTables', []))
    # Drop presentation marks on the Markdown table separator but retain punctuation in answers.
    normalize = lambda value: _normalize(re.sub(r'(?m)^\s*\|[:| -]+\|\s*$', '', value))
    rules = part.get('scoringRules') or {}
    config = {**(rules.get('deterministic') or {})}
    config.pop('certificateId', None)
    points = [{key: (_normalize(value) if key == 'text' else value) for key, value in point.items()}
              for point in part['markingPoints']]
    facts = dict(stem=normalize(shared), prompt=normalize(wording), marks=part['marks'],
                 points=points, rules={**rules, 'deterministic':config or None},
                 alternatives=[_normalize(value) for value in part.get('alternatives', [])],
                 visuals=_meaningful_visuals([*snapshot.get('sharedVisuals', []),
                                             *part.get('visualAssetIds', [])], table_ids))
    digest = hashlib.sha256(json.dumps(facts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return str(release.question_id), release.part_label, digest


def identities(db, releases):
    from app.models import DocumentAsset

    if not releases:
        return {}
    sources = dict(db.execute(select(OfficialPaperReviewQuestion.id, OfficialPaperReviewQuestion.review_data)
        .where(OfficialPaperReviewQuestion.id.in_({release.question_id for release in releases}))).all())
    visual_ids = {uuid.UUID(ident) for release in releases for ident in [
        *release.snapshot.get('sharedVisuals', []), *release.snapshot['part'].get('visualAssetIds', [])]}
    table_ids = {str(asset.id) for asset in db.scalars(select(DocumentAsset).where(DocumentAsset.id.in_(visual_ids)))
                 if asset.asset_metadata.get('kind') == 'table'}
    return {release.id: identity(release, sources.get(release.question_id), table_ids) for release in releases}


def record(db, row, item, *, submitted_at=None):
    if not row.provenance.get('guidedPractice') or item.get('answer') is None or not item.get('releaseId'):
        return
    release_id = uuid.UUID(item['releaseId'])
    ref = item.get('practiceIdentity')
    if ref is None:
        release = db.get(TutorPaperRelease, release_id)
        if release is None:
            return
        ref = identities(db, [release])[release_id]
    question_id, part_label, content_key = ref
    maximum = item['marks']
    feedback = item.get('feedback') or {}
    score = feedback.get('score')
    if isinstance(score, bool) or not isinstance(score, int) or not 0 <= score <= maximum:
        score = None
    stars, xp = reward(score, maximum)
    existing = db.get(GuidedPracticeAttempt, row.id)
    if existing:
        submitted_at = existing.submitted_at
    else:
        submitted_at = submitted_at or datetime.now(timezone.utc)
    statement = insert(GuidedPracticeAttempt).values(id=row.id, student_id=row.student_id,
        question_id=uuid.UUID(question_id), release_id=release_id, part_label=part_label, content_key=content_key,
        submitted_at=submitted_at, score=score, maximum=maximum, half_stars=stars, xp=xp)
    db.execute(statement.on_conflict_do_update(index_elements=['id'], where=(
        GuidedPracticeAttempt.score.is_(None) & statement.excluded.score.is_not(None)), set_={
        'score': statement.excluded.score, 'half_stars': statement.excluded.half_stars, 'xp': statement.excluded.xp,
    }))
    stored = db.get(GuidedPracticeAttempt, row.id, populate_existing=True)
    item['reward'] = {'stars': None if stored.half_stars is None else stored.half_stars / 2, 'xp': stored.xp}


def stats(db, student_id, question_ids):
    if not question_ids:
        return {}
    query = select(GuidedPracticeAttempt.question_id, GuidedPracticeAttempt.part_label, GuidedPracticeAttempt.content_key,
                   func.count(), func.avg(GuidedPracticeAttempt.half_stars)).where(
        GuidedPracticeAttempt.student_id == student_id, GuidedPracticeAttempt.question_id.in_(question_ids)).group_by(
        GuidedPracticeAttempt.question_id, GuidedPracticeAttempt.part_label, GuidedPracticeAttempt.content_key)
    return {(str(question), label, content): {'attemptCount': count, 'averageStars': float(stars) / 2 if stars is not None else None}
            for question, label, content, count, stars in db.execute(query)}


def totals(db, students):
    if not students:
        return {}
    from app.models import PracticeFeedback

    totals = dict(db.execute(select(GuidedPracticeAttempt.student_id, func.sum(GuidedPracticeAttempt.xp))
        .where(GuidedPracticeAttempt.student_id.in_(students)).group_by(GuidedPracticeAttempt.student_id)).all())
    awards = db.execute(select(PracticeFeedback.student_id, func.sum(func.coalesce(PracticeFeedback.context["bonusXp"].as_integer(), 10)))
        .where(PracticeFeedback.student_id.in_(students), PracticeFeedback.xp_awarded.is_(True))
        .group_by(PracticeFeedback.student_id))
    for student_id, xp in awards:
        totals[student_id] = totals.get(student_id, 0) + xp
    return totals


def today_activity(db, student_id, now=None):
    from app.models import PracticeFeedback

    now = now or datetime.now(timezone.utc)
    today = now.date()
    dates = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    start = datetime.combine(dates[0], datetime.min.time(), tzinfo=timezone.utc)
    attempt = GuidedPracticeAttempt
    day = func.date(func.timezone("UTC", attempt.submitted_at))
    subject = TutorPaperRelease.snapshot["subjectId"].as_string()
    rows = db.execute(select(day, subject, func.sum(attempt.xp), func.count())
        .outerjoin(TutorPaperRelease, TutorPaperRelease.id == attempt.release_id)
        .where(attempt.student_id == student_id, attempt.submitted_at >= start, attempt.submitted_at <= now)
        .group_by(day, subject))
    xp_by_day = dict.fromkeys(dates, 0)
    subjects = {}
    for date, subject_id, xp, count in rows:
        xp_by_day[date] += xp
        if subject_id:
            subjects[subject_id] = subjects.get(subject_id, 0) + count
    feedback_day = func.date(func.timezone("UTC", PracticeFeedback.created_at))
    feedback = db.execute(select(feedback_day, func.sum(func.coalesce(PracticeFeedback.context["bonusXp"].as_integer(), 10))).where(
        PracticeFeedback.student_id == student_id, PracticeFeedback.xp_awarded.is_(True),
        PracticeFeedback.created_at >= start, PracticeFeedback.created_at <= now,
    ).group_by(feedback_day))
    for date, xp in feedback:
        xp_by_day[date] += xp
    return {
        "totalXp": totals(db, [student_id]).get(student_id, 0),
        "dailyXp": [{"date": date.isoformat(), "xp": xp} for date, xp in xp_by_day.items()],
        "subjectAttempts": subjects,
    }
