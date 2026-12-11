"""Add shift, customer, credit_entry, supplier_invoice, supplier_payment

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None

MONEY = sa.Numeric(12, 2)
NOW = sa.text('now()')


def upgrade() -> None:
    op.create_table('shift',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('status', sa.String(10), nullable=False),
        sa.Column('opened_at', sa.DateTime(), nullable=False),
        sa.Column('closed_at', sa.DateTime()),
        sa.Column('opened_by', sa.Text()),
        sa.Column('closed_by', sa.Text()),
        sa.Column('opening_float', MONEY, nullable=False),
        sa.Column('counted_cash', MONEY),
        sa.Column('non_cash_total', MONEY),
        sa.Column('sales_total', MONEY),
        sa.Column('expected_cash', MONEY),
        sa.Column('difference', MONEY),
        sa.Column('note', sa.Text()))
    op.create_index('uq_one_open_shift', 'shift', ['status'], unique=True, postgresql_where=sa.text("status = 'open'"))
    op.create_table('customer',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.Text(), nullable=False),
        sa.Column('code', sa.String(40), unique=True),
        sa.Column('phone', sa.String(40)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=NOW, nullable=False))
    op.create_table('credit_entry',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('customer_id', sa.Integer(), sa.ForeignKey('customer.id'), nullable=False),
        sa.Column('kind', sa.String(10), nullable=False),
        sa.Column('amount', MONEY, nullable=False),
        sa.Column('entry_date', sa.Date(), nullable=False),
        sa.Column('note', sa.Text()),
        sa.Column('actor', sa.Text()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column('voided_at', sa.DateTime(timezone=True)),
        sa.CheckConstraint('amount > 0'),
        sa.CheckConstraint("kind in ('charge','payment')"))
    op.create_index('ix_credit_entry_customer_id', 'credit_entry', ['customer_id'])
    op.create_table('supplier_invoice',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('supplier_source_id', sa.String(64), nullable=False),
        sa.Column('invoice_no', sa.Text()),
        sa.Column('invoice_date', sa.Date(), nullable=False),
        sa.Column('due_date', sa.Date()),
        sa.Column('amount', MONEY, nullable=False),
        sa.Column('purchase_no', sa.String(64), unique=True),
        sa.Column('note', sa.Text()),
        sa.Column('actor', sa.Text()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column('voided_at', sa.DateTime(timezone=True)),
        sa.CheckConstraint('amount > 0'))
    op.create_index('ix_supplier_invoice_supplier_source_id', 'supplier_invoice', ['supplier_source_id'])
    op.create_table('supplier_payment',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('supplier_source_id', sa.String(64), nullable=False),
        sa.Column('amount', MONEY, nullable=False),
        sa.Column('paid_date', sa.Date(), nullable=False),
        sa.Column('note', sa.Text()),
        sa.Column('actor', sa.Text()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column('voided_at', sa.DateTime(timezone=True)),
        sa.CheckConstraint('amount > 0'))
    op.create_index('ix_supplier_payment_supplier_source_id', 'supplier_payment', ['supplier_source_id'])


def downgrade() -> None:
    op.drop_table('supplier_payment')
    op.drop_table('supplier_invoice')
    op.drop_table('credit_entry')
    op.drop_table('customer')
    op.drop_index('uq_one_open_shift', table_name='shift')
    op.drop_table('shift')
