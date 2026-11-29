"""Move past-paper chat grants from environment configuration to student profiles."""
import json
import os
from uuid import UUID

from alembic import op
from dotenv import dotenv_values
import sqlalchemy as sa

revision = "0028_student_past_paper_chat"
down_revision = "0027_guided_practice_attempts"
branch_labels = None
depends_on = None


def upgrade():
    key = "AKURU_TUTOR_PAST_PAPER_CHAT_STUDENT_IDS"
    raw = os.environ.get(key, dotenv_values(".env").get(key) or "[]")
    student_ids = json.loads(raw)
    if not isinstance(student_ids, list):
        raise ValueError(f"{key} must be a JSON list of student UUIDs.")
    student_ids = [UUID(value) for value in student_ids]

    op.add_column("student_profiles", sa.Column(
        "past_paper_chat_enabled", sa.Boolean(), nullable=False, server_default=sa.false(),
    ))
    if student_ids:
        profiles = sa.table("student_profiles",
            sa.column("student_id", sa.Uuid()), sa.column("past_paper_chat_enabled", sa.Boolean()))
        op.execute(
            profiles.update().where(profiles.c.student_id.in_(student_ids))
            .values(past_paper_chat_enabled=True)
        )


def downgrade():
    op.drop_column("student_profiles", "past_paper_chat_enabled")
