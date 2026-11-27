from app.errors import DomainError
from app.models import StudentFeatureAudience, StudentRollout

FEATURES = ('tutor_text', 'tutor_voice', 'tutor_tools')


def is_premier(db, student_id):
    row = db.get(StudentRollout, student_id)
    return bool(row and row.premier)


def allowed(db, student_id, feature):
    audience = db.get(StudentFeatureAudience, feature)
    return (not audience or audience.audience == 'all'
            or (audience.audience == 'premier' and is_premier(db, student_id)))


def require(db, student_id, feature):
    if not allowed(db, student_id, feature):
        raise DomainError('student_feature_audience', 'This feature has not been released to your student category.', 403)
