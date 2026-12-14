"""Add assistant_run.username (per-user daily question and token caps)

Revision ID: 0010
Revises: 0009
"""
from alembic import op
import sqlalchemy as sa

revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('assistant_run', sa.Column('username', sa.String(60)))
    op.create_index('ix_assistant_run_user_day', 'assistant_run', ['username', 'asked_at'])


def downgrade() -> None:
    op.drop_index('ix_assistant_run_user_day', table_name='assistant_run')
    op.drop_column('assistant_run', 'username')
