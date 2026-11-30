"""Give Guided Practice its own active session, separate from Tutor Room."""
import sqlalchemy as sa
from alembic import op

revision = "0029_practice_session_isolation"
down_revision = "0028_student_past_paper_chat"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("tutor_sessions", sa.Column("channel", sa.String(16), server_default="chat", nullable=False))
    op.alter_column("tutor_sessions", "current_profile_version_id", nullable=True)
    op.alter_column("tutor_turns", "profile_version_id", nullable=True)
    op.create_check_constraint("ck_tutor_session_channel", "tutor_sessions", "channel IN ('chat','guided')")
    op.create_check_constraint("ck_chat_session_profile", "tutor_sessions",
                               "channel <> 'chat' OR current_profile_version_id IS NOT NULL")
    op.drop_index("uq_active_tutor_session_per_student", table_name="tutor_sessions")
    op.create_index("uq_active_tutor_session_per_channel", "tutor_sessions", ["student_id", "channel"],
                    unique=True, postgresql_where=sa.text("status = 'active'"))
    op.drop_constraint("uq_tutor_session_start_request", "tutor_sessions", type_="unique")
    op.create_unique_constraint("uq_tutor_session_channel_request", "tutor_sessions",
                                ["student_id", "channel", "start_request_key"])
    # Transfer only in-flight Practice. Tutor chat turns and completed records stay in place.
    op.execute("""
        WITH source AS (
            SELECT s.id AS old_id, s.public_ref AS old_ref, q.id AS set_id,
                   s.student_id, s.subject_id, s.active_topic_id, q.created_at,
                   gen_random_uuid() AS new_id
            FROM tutor_sessions s JOIN tutor_question_sets q ON q.session_id = s.id
            WHERE s.status = 'active' AND q.status = 'active'
              AND q.provenance->>'guidedPractice' = 'true'
        ), created AS (
            INSERT INTO tutor_sessions (id, public_ref, student_id, subject_id, active_topic_id,
                channel, chat_scope, start_request_key, started_at)
            SELECT new_id, 'practice_' || replace(new_id::text, '-', ''), student_id,
                subject_id, active_topic_id, 'guided', 'subject', 'migration:' || new_id::text, created_at
            FROM source
            RETURNING id, public_ref
        )
        UPDATE tutor_question_sets AS q
        SET session_id = created.id,
            items = replace(q.items::text,
                '/tutoring/sessions/' || source.old_ref || '/question-set/assets/',
                '/tutoring/guided-practice/sessions/' || created.public_ref || '/question-set/assets/')::json
        FROM source JOIN created ON created.id = source.new_id
        WHERE q.id = source.set_id
    """)


def downgrade():
    raise RuntimeError("Practice session isolation is a forward-only migration.")
