"""Store one Community reaction per student and Practice post."""
import sqlalchemy as sa
from alembic import op

revision = "0031_community_practice_hearts"
down_revision = "0030_guided_xp_per_mark"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("community_practice_hearts",
        sa.Column("set_id", sa.Uuid(), sa.ForeignKey("tutor_question_sets.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("student_id", sa.Uuid(), sa.ForeignKey("community_profiles.student_id", ondelete="CASCADE"), primary_key=True),
    )


def downgrade():
    op.drop_table("community_practice_hearts")
