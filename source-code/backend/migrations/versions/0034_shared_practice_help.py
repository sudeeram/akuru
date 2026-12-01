"""Store shared help, deliveries and finalised cost allocations."""
import sqlalchemy as sa
from alembic import op

revision = "0034_shared_practice_help"
down_revision = "0033_practice_tutor_channel"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("shared_practice_help",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("release_id", sa.Uuid(), nullable=False, index=True),
        sa.Column("action", sa.String(10), nullable=False),
        sa.Column("inputs", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("response", sa.Text()),
        sa.Column("invocation_id", sa.Uuid(), sa.ForeignKey("ai_invocations.id", ondelete="RESTRICT")),
        sa.Column("first_month", sa.String(7)),
        sa.Column("closed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("uq_shared_practice_help_active", "shared_practice_help", ["fingerprint"],
                    unique=True, postgresql_where=sa.text("active"))
    op.create_table("shared_practice_deliveries",
        sa.Column("help_id", sa.Uuid(), sa.ForeignKey("shared_practice_help.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("set_id", sa.Uuid(), sa.ForeignKey("tutor_question_sets.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("student_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False),
        sa.Column("month", sa.String(7), nullable=False),
    )
    op.create_table("shared_practice_allocations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("help_id", sa.Uuid(), sa.ForeignKey("shared_practice_help.id", ondelete="RESTRICT"), index=True, nullable=False),
        sa.Column("student_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), index=True),
        sa.Column("usd", sa.String(64), nullable=False),
    )


def downgrade():
    raise RuntimeError("Shared Practice help accounting is a forward-only migration.")
