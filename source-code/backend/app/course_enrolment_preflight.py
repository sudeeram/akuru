"""Read-only enrolment and course access comparison for release preparation."""
from collections import Counter
import json

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.database import engine
from app.models import (
    Assessment, CourseSubject, FlashcardDeck, OfficialMaterialVersion, StudentProfile,
    StudentProgression, StudentSubject, Textbook, TutorPaperRelease, TutorSession, User,
)
from app.services.curriculum_plans import legacy_student_coverage, published_course_topics


def _counts(db):
    return {
        "textbooks": db.scalar(select(func.count()).select_from(Textbook)),
        "activeAssessments": db.scalar(select(func.count()).select_from(Assessment).where(
            Assessment.status == "active", Assessment.ends_at > func.now())),
        "publishedExamMaterials": db.scalar(select(func.count()).select_from(OfficialMaterialVersion).where(
            OfficialMaterialVersion.status == "published")),
        "releasedFlashcardDecks": db.scalar(select(func.count()).select_from(FlashcardDeck).where(
            FlashcardDeck.status == "released")),
        "enabledTutorPaperReleases": db.scalar(select(func.count()).select_from(TutorPaperRelease).where(
            TutorPaperRelease.enabled.is_(True))),
        "tutorSessions": db.scalar(select(func.count()).select_from(TutorSession)),
    }


def compare(db):
    totals = Counter()
    by_subject = {}
    learner_topics = {}
    changed_students = set()
    offered = set(db.execute(select(CourseSubject.course_id, CourseSubject.subject_id)).tuples())
    students = db.scalars(select(StudentProfile).join(User, User.id == StudentProfile.student_id)
                          .where(User.is_active.is_(True))).all()
    for profile in students:
        old_periods = list(db.scalars(select(StudentProgression).where(
            StudentProgression.student_id == profile.student_id)))
        old_courses = {row.course_id for row in old_periods}
        if not profile.course_id:
            totals["unresolvedStudents"] += 1
            if len(old_courses) > 1:
                totals["conflictingLegacyCourses"] += 1
        subjects = list(db.scalars(select(StudentSubject.subject_id).where(
            StudentSubject.student_id == profile.student_id)))
        for subject in subjects:
            old = {item.topicRef for item in legacy_student_coverage(db, profile.student_id, subject).coveredTopics}
            key = (profile.course_id, subject)
            if key not in offered:
                totals["unmatchedSubjectAssignments"] += 1
                new = set()
            else:
                if key not in learner_topics:
                    learner_topics[key] = {topic.public_ref for topic, _ in published_course_topics(db, *key)}
                new = learner_topics[key]
            added, removed = new - old, old - new
            if added or removed:
                changed_students.add(profile.student_id)
                counts = by_subject.setdefault(f"{profile.course_id or 'unassigned'}/{subject}", Counter())
                counts["affectedLearnerSubjects"] += 1
                counts["addedTopicEntitlements"] += len(added)
                counts["removedTopicEntitlements"] += len(removed)
    return {"activeStudents": len(students), "affectedStudents": len(changed_students),
            "unresolvedStudents": totals["unresolvedStudents"],
            "conflictingLegacyCourses": totals["conflictingLegacyCourses"],
            "unmatchedSubjectAssignments": totals["unmatchedSubjectAssignments"],
            "changesByCourseSubject": by_subject, "inventory": _counts(db)}


if __name__ == "__main__":
    with Session(engine) as db:
        db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        print(json.dumps(compare(db), indent=2, sort_keys=True))
