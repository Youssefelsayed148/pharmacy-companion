"""Add app_user, app_session, activity_log, backup_run

Revision ID: 0009
Revises: 0008
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None
NOW = sa.text('now()')


def upgrade() -> None:
    op.create_table('app_user',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('username', sa.String(60), nullable=False, unique=True),
        sa.Column('display_name', sa.Text()),
        sa.Column('password_hash', sa.Text(), nullable=False),
        sa.Column('role', sa.String(12), nullable=False),
        sa.Column('active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.CheckConstraint("role in ('owner','pharmacist','cashier')"))
    op.create_table('app_session',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('token_hash', sa.String(64), nullable=False, unique=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('app_user.id', ondelete='CASCADE'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False))
    op.create_index('ix_app_session_user_id', 'app_session', ['user_id'])
    op.create_table('activity_log',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('at', sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column('username', sa.String(60)),
        sa.Column('role', sa.String(12)),
        sa.Column('action', sa.String(60), nullable=False),
        sa.Column('target', sa.Text()),
        sa.Column('detail', postgresql.JSONB(astext_type=sa.Text())))
    op.create_index('ix_activity_log_at', 'activity_log', ['at'])
    op.create_index('ix_activity_log_action', 'activity_log', ['action'])
    op.create_table('backup_run',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('finished_at', sa.DateTime(timezone=True)),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('file_name', sa.Text()),
        sa.Column('size_bytes', sa.Integer()),
        sa.Column('error', sa.Text()))


def downgrade() -> None:
    op.drop_table('backup_run')
    op.drop_table('activity_log')
    op.drop_table('app_session')
    op.drop_table('app_user')
