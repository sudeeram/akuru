"""Current course and course-scoped subject access."""
from sqlalchemy import select

from app.config import get_settings
from app.errors import DomainError
from app.models import Course, CourseSubject, StudentProfile, StudentSubject

COURSES = {"igcse": "iGCSE", "ilower-secondary": "iLower Secondary", "iprimary": "iPrimary"}


def enabled():
    return get_settings().course_only_enrolment


def current_course(db, student_id):
    if not enabled():
        return "igcse"
    profile = db.get(StudentProfile, student_id)
    return profile.course_id if profile else None


def can_access(db, student_id, course_id, subject_id):
    return (bool(course_id) and current_course(db, student_id) == course_id
            and db.get(StudentSubject, (student_id, subject_id)) is not None
            and (not enabled() or db.get(CourseSubject, (course_id, subject_id)) is not None))


def options(db):
    offerings = {course: [] for course in COURSES}
    for course, subject in db.execute(select(CourseSubject.course_id, CourseSubject.subject_id)
                                      .order_by(CourseSubject.subject_id)):
        if course in offerings:
            offerings[course].append(subject)
    return offerings


def validate(db, course_id, subjects):
    if course_id not in COURSES or not db.get(Course, course_id):
        raise DomainError("invalid_course", "Choose iGCSE, iLower Secondary or iPrimary.", 422)
    offered = set(options(db)[course_id])
    if not subjects.issubset(offered):
        raise DomainError("invalid_subjects", "Choose subjects offered by this course.", 422)
