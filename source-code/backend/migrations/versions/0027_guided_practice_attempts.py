"""Record per-student Guided Tutor attempts, ratings and XP."""
from alembic import op
import sqlalchemy as sa

revision = "0027_guided_practice_attempts"
down_revision = "0026_course_only_enrolment"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("guided_practice_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("student_id", sa.Uuid(), sa.ForeignKey("student_profiles.student_id", ondelete="CASCADE"), nullable=False),
        sa.Column("question_id", sa.Uuid(), nullable=False),
        sa.Column("release_id", sa.Uuid(), nullable=False),
        sa.Column("part_label", sa.String(40), nullable=False),
        sa.Column("content_key", sa.String(64), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("score", sa.Integer()),
        sa.Column("maximum", sa.Integer(), nullable=False),
        sa.Column("half_stars", sa.Integer()),
        sa.Column("xp", sa.Integer(), nullable=False),
        sa.CheckConstraint("maximum > 0 AND (score IS NULL OR score BETWEEN 0 AND maximum)", name="ck_guided_attempt_score"),
        sa.CheckConstraint("(score IS NULL AND half_stars IS NULL) OR (score IS NOT NULL AND half_stars IS NOT NULL AND half_stars BETWEEN 0 AND 10)", name="ck_guided_attempt_stars"),
        sa.CheckConstraint("xp BETWEEN 10 AND 100 AND xp % 10 = 0", name="ck_guided_attempt_xp"),
    )
    op.create_index("ix_guided_attempt_student_item", "guided_practice_attempts",
                    ["student_id", "question_id", "part_label", "content_key"])


def downgrade():
    op.drop_table("guided_practice_attempts")
