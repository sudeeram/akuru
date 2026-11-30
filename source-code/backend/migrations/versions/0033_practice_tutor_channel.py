"""Isolate the chat attached to each Guided Practice question."""
import sqlalchemy as sa
from alembic import op

revision = "0033_practice_tutor_channel"
down_revision = "0032_practice_feedback"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_tutor_session_channel", "tutor_sessions", type_="check")
    op.create_check_constraint("ck_tutor_session_channel", "tutor_sessions",
                               "channel IN ('chat','guided','practice_tutor')")
    op.drop_index("uq_active_tutor_session_per_channel", table_name="tutor_sessions")
    op.create_index("uq_active_tutor_session_per_channel", "tutor_sessions", ["student_id", "channel"],
                    unique=True, postgresql_where=sa.text("status = 'active' AND channel <> 'practice_tutor'"))


def downgrade():
    raise RuntimeError("Practice Tutor conversations use a forward-only migration.")
