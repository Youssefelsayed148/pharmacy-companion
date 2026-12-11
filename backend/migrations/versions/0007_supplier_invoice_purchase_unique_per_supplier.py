"""Make supplier_invoice.purchase_no unique per supplier (purchase numbers repeat across suppliers)

Revision ID: 0007
Revises: 0006
"""
from alembic import op

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint('supplier_invoice_purchase_no_key', 'supplier_invoice', type_='unique')
    op.create_unique_constraint('uq_supplier_invoice_supplier_purchase', 'supplier_invoice',
                                ['supplier_source_id', 'purchase_no'])


def downgrade() -> None:
    op.drop_constraint('uq_supplier_invoice_supplier_purchase', 'supplier_invoice', type_='unique')
    op.create_unique_constraint('supplier_invoice_purchase_no_key', 'supplier_invoice', ['purchase_no'])
