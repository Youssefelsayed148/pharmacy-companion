"""Tasks, assistant drafts, outgoing messages, and unverified numbers of an assistant answer

Revision ID: 0015
Revises: 0014
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None


def upgrade() -> None:
    ts = sa.DateTime(timezone=True)
    op.create_table(
        'task',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('note', sa.Text()),
        sa.Column('assignee', sa.String(60)),
        sa.Column('due_on', sa.Date()),
        sa.Column('status', sa.String(12), nullable=False),
        sa.Column('source', sa.String(12), nullable=False),
        sa.Column('template', sa.String(40)),
        sa.Column('data', postgresql.JSONB()),
        sa.Column('dedupe_key', sa.String(120), unique=True),
        sa.Column('created_by', sa.String(60)),
        sa.Column('created_at', ts, server_default=sa.func.now(), nullable=False),
        sa.Column('ended_by', sa.String(60)),
        sa.Column('ended_at', ts),
        sa.CheckConstraint("status in ('open','done','cancelled')", name='ck_task_status'))
    op.create_index('ix_task_status', 'task', ['status'])
    op.create_table(
        'assistant_draft',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('kind', sa.String(10), nullable=False),
        sa.Column('content', postgresql.JSONB(), nullable=False),
        sa.Column('unverified', postgresql.JSONB()),
        sa.Column('status', sa.String(12), nullable=False),
        sa.Column('created_by', sa.String(60), nullable=False),
        sa.Column('created_at', ts, server_default=sa.func.now(), nullable=False),
        sa.Column('decided_at', ts))
    op.create_index('ix_assistant_draft_status', 'assistant_draft', ['status'])
    op.create_index('ix_assistant_draft_created_by', 'assistant_draft', ['created_by'])
    op.create_table(
        'outbound_message',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('key', sa.String(40), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('status', sa.String(10), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('parts_done', sa.Integer(), nullable=False),
        sa.Column('next_attempt_at', ts, nullable=False),
        sa.Column('error', sa.Text()),
        sa.Column('queued_at', ts, nullable=False),
        sa.Column('updated_at', ts, nullable=False),
        sa.UniqueConstraint('key', 'day', name='uq_outbound_key_day'))
    op.create_index('ix_outbound_message_status', 'outbound_message', ['status'])
    op.add_column('assistant_run', sa.Column('unverified', postgresql.JSONB()))
    # Scheduled messages are now off until an owner switches them on. Where the daily report already goes out,
    # keep it going.
    op.execute("""INSERT INTO settings (key, value)
                  SELECT 'automation', '{"sends": {"daily": true}}'::jsonb
                  WHERE EXISTS (SELECT 1 FROM notification_log WHERE kind = 'telegram_daily' AND status = 'ok')
                  ON CONFLICT (key) DO NOTHING""")


def downgrade() -> None:
    op.execute("DELETE FROM settings WHERE key IN ('automation', 'assistant_monthly_tokens')")
    op.drop_column('assistant_run', 'unverified')
    op.drop_table('outbound_message')
    op.drop_table('assistant_draft')
    op.drop_table('task')
