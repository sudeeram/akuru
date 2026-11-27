"""Add course-only enrolment without rewriting historical progression."""
from alembic import op
import sqlalchemy as sa

revision = "0026_course_only_enrolment"
down_revision = "0025_student_rollout_coins"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("student_profiles", sa.Column("course_id", sa.String(32),
        sa.ForeignKey("courses.id", ondelete="RESTRICT")))
    op.create_table("course_subjects",
        sa.Column("course_id", sa.String(32), sa.ForeignKey("courses.id", ondelete="RESTRICT"), primary_key=True),
        sa.Column("subject_id", sa.String(32), sa.ForeignKey("subjects.id", ondelete="RESTRICT"), primary_key=True))
    op.execute("""
        INSERT INTO course_subjects (course_id, subject_id)
        SELECT courses.id, subjects.id FROM courses CROSS JOIN subjects
        WHERE courses.id = 'igcse'
        AND subjects.id IN ('english','maths','ict','biology','chemistry','physics','french','human-biology')
        ON CONFLICT DO NOTHING
    """)
    op.execute("""
        UPDATE student_profiles AS profile SET course_id = candidate.course_id
        FROM (
            SELECT student_id, min(course_id) AS course_id FROM student_progressions
            GROUP BY student_id
            HAVING count(DISTINCT course_id) = 1 AND count(*) FILTER (WHERE is_current) = 1
        ) AS candidate
        WHERE profile.student_id = candidate.student_id AND profile.course_id IS NULL
    """)
    for column in ("plan_id", "grade", "term"):
        op.alter_column("assessment_curriculum_snapshots", column, nullable=True)
    for column in ("grade", "term"):
        op.alter_column("assessment_blueprints", column, nullable=True)
    op.drop_constraint("ck_assessment_blueprint_period", "assessment_blueprints", type_="check")
    op.create_check_constraint("ck_assessment_blueprint_period", "assessment_blueprints",
        "(grade IS NULL AND term IS NULL) OR (grade IS NOT NULL AND term IS NOT NULL AND grade IN (10, 11) AND term IN (1, 2, 3))")


def downgrade():
    raise RuntimeError("Switch back to legacy application mode or restore a reviewed backup.")
