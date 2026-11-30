"""Allow mark-based Guided Practice XP while preserving historical awards."""
from alembic import op

revision = "0030_guided_xp_per_mark"
down_revision = "0029_practice_session_isolation"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_guided_attempt_xp", "guided_practice_attempts", type_="check")
    # Keep existing awards valid while allowing larger allocations on higher-mark questions.
    op.create_check_constraint("ck_guided_attempt_xp", "guided_practice_attempts",
                               "xp >= 10 AND (xp <= 100 OR xp <= 10 + 20 * maximum) AND xp % 10 = 0")


def downgrade():
    raise RuntimeError("This migration is forward-only to preserve higher-mark XP awards.")
