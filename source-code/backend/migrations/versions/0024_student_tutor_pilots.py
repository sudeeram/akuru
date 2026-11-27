"""Store Admin-managed per-student Tutor pilot overrides."""
from alembic import op
import sqlalchemy as sa

revision = '0024_student_tutor_pilots'
down_revision = '0023_tutor_question_sets'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'student_tutor_pilots',
        sa.Column('student_id', sa.Uuid(), sa.ForeignKey('student_profiles.student_id', ondelete='CASCADE'),
                  primary_key=True),
        sa.Column('expires_at', sa.DateTime(timezone=True)),
    )


def downgrade():
    op.drop_table('student_tutor_pilots')
