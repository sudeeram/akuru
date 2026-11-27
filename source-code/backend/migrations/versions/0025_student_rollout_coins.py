"""Student release audiences, support role and per-student coin ledger."""
from alembic import op
import sqlalchemy as sa

revision = '0025_student_rollout_coins'
down_revision = '0024_student_tutor_pilots'
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint('ck_users_role', 'users', type_='check')
    op.create_check_constraint('ck_users_role', 'users', "role IN ('admin','operator','parent','student')")
    student_fk = lambda: sa.ForeignKey('student_profiles.student_id', ondelete='CASCADE')
    op.create_table('student_rollouts',
                    sa.Column('student_id', sa.Uuid(), student_fk(), primary_key=True),
                    sa.Column('premier', sa.Boolean(), nullable=False))
    op.create_table('student_feature_audiences',
                    sa.Column('feature', sa.String(60), primary_key=True),
                    sa.Column('audience', sa.String(16), nullable=False),
                    sa.CheckConstraint("audience IN ('off','premier','all')", name='ck_student_feature_audience'))
    op.create_table('student_coin_wallets',
                    sa.Column('student_id', sa.Uuid(), student_fk(), primary_key=True),
                    sa.Column('balance', sa.Integer(), nullable=False),
                    sa.Column('baseline', sa.Integer(), nullable=False),
                    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
                    sa.CheckConstraint('balance BETWEEN 0 AND baseline', name='ck_student_coin_balance'))
    op.create_table('student_coin_events',
                    sa.Column('id', sa.Uuid(), primary_key=True),
                    sa.Column('student_id', sa.Uuid(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
                    sa.Column('actor_id', sa.Uuid(), sa.ForeignKey('users.id', ondelete='SET NULL')),
                    sa.Column('operation', sa.String(120), nullable=False),
                    sa.Column('kind', sa.String(16), nullable=False),
                    sa.Column('coins', sa.Integer(), nullable=False),
                    sa.Column('detail', sa.JSON(), nullable=False),
                    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
                    sa.UniqueConstraint('student_id', 'operation', 'kind', name='uq_student_coin_event'))
    for col in ('student_id', 'actor_id'):
        op.create_index('ix_student_coin_events_' + col, 'student_coin_events', [col])


def downgrade():
    for table in ('student_coin_events', 'student_coin_wallets', 'student_feature_audiences', 'student_rollouts'):
        op.drop_table(table)
    op.drop_constraint('ck_users_role', 'users', type_='check')
    op.create_check_constraint('ck_users_role', 'users', "role IN ('admin','parent','student')")
