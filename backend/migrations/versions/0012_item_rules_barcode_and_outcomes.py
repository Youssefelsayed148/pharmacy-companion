"""Per-product planning values, item barcode, and the outcome of a handled alert

Revision ID: 0012
Revises: 0011
"""
from alembic import op
import sqlalchemy as sa

revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'item_rule',
        sa.Column('item_source_id', sa.String(64), primary_key=True),
        sa.Column('reorder_point', sa.Integer()),
        sa.Column('pack_size', sa.Integer()),
        sa.Column('min_order_qty', sa.Integer()),
        sa.Column('updated_by', sa.String(60)),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('reorder_point is null or reorder_point >= 0', name='ck_item_rule_reorder'),
        sa.CheckConstraint('pack_size is null or pack_size >= 1', name='ck_item_rule_pack'),
        sa.CheckConstraint('min_order_qty is null or min_order_qty >= 1', name='ck_item_rule_min_order'))
    op.add_column('item', sa.Column('barcode', sa.String(64)))
    op.create_index('ix_item_barcode', 'item', ['barcode'])
    op.add_column('alert_action', sa.Column('outcome', sa.String(20)))


def downgrade() -> None:
    op.drop_column('alert_action', 'outcome')
    op.drop_index('ix_item_barcode', table_name='item')
    op.drop_column('item', 'barcode')
    op.drop_table('item_rule')
