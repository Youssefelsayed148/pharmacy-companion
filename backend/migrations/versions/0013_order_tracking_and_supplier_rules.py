"""Order request id, receipt tracking, order history, and per-supplier ordering values

Revision ID: 0013
Revises: 0012
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('order_draft', sa.Column('request_id', sa.String(64)))
    op.add_column('order_draft', sa.Column('purchases_seen', sa.Integer()))
    op.add_column('order_draft', sa.Column('ended_at', sa.DateTime(timezone=True)))
    op.create_unique_constraint('uq_order_draft_request', 'order_draft', ['request_id'])
    op.create_table(
        'order_event',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('order_id', sa.Integer(), sa.ForeignKey('order_draft.id', ondelete='CASCADE'), nullable=False),
        sa.Column('event', sa.String(20), nullable=False),
        sa.Column('detail', JSONB()),
        sa.Column('actor', sa.String(60)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index('ix_order_event_order_id', 'order_event', ['order_id'])
    op.create_table(
        'supplier_rule',
        sa.Column('supplier_source_id', sa.String(64), primary_key=True),
        sa.Column('lead_time_days', sa.Integer()),
        sa.Column('min_order_value', sa.Numeric(12, 2)),
        sa.Column('updated_by', sa.String(60)),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('lead_time_days is null or lead_time_days >= 0', name='ck_supplier_rule_lead'),
        sa.CheckConstraint('min_order_value is null or min_order_value >= 0', name='ck_supplier_rule_min_value'))


def downgrade() -> None:
    op.drop_table('supplier_rule')
    op.drop_table('order_event')
    op.drop_constraint('uq_order_draft_request', 'order_draft', type_='unique')
    for column in ('ended_at', 'purchases_seen', 'request_id'):
        op.drop_column('order_draft', column)
