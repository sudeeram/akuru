"""Add Guided Practice pilot feedback and its XP ledger."""
from alembic import op
import sqlalchemy as sa

revision = "0032_practice_feedback"
down_revision = "0031_community_practice_hearts"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("student_rollouts", sa.Column("practice_feedback", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_table(
        "practice_feedback",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("student_id", sa.Uuid(), sa.ForeignKey("student_profiles.student_id", ondelete="CASCADE"), nullable=False),
        sa.Column("set_id", sa.Uuid(), sa.ForeignKey("tutor_question_sets.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("question_id", sa.Uuid(), nullable=False),
        sa.Column("part_label", sa.String(40), nullable=False),
        sa.Column("release_id", sa.Uuid(), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("areas", sa.JSON(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("response_ref", sa.String(48)),
        sa.Column("context", sa.JSON(), nullable=False),
        sa.Column("xp_awarded", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="ck_practice_feedback_rating"),
        sa.CheckConstraint("status IN ('new','in_review','resolved')", name="ck_practice_feedback_status"),
    )
    op.create_index("ix_practice_feedback_queue", "practice_feedback", ["status", "created_at"])
    op.create_index("uq_practice_feedback_xp", "practice_feedback", ["student_id", "question_id", "part_label"],
                    unique=True, postgresql_where=sa.text("xp_awarded"))


def downgrade():
    op.drop_table("practice_feedback")
    op.drop_column("student_rollouts", "practice_feedback")
