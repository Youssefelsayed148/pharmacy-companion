"""When the sales behind a shift were last read, the kind of a report run, and who an alert is assigned to

Revision ID: 0014
Revises: 0013
"""
from alembic import op
import sqlalchemy as sa

revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('shift', sa.Column('sales_data_until', sa.DateTime()))
    op.add_column('report_run', sa.Column('kind', sa.String(10), server_default='daily', nullable=False))
    op.add_column('alert', sa.Column('assignee', sa.String(60)))


def downgrade() -> None:
    op.drop_column('alert', 'assignee')
    op.drop_column('report_run', 'kind')
    op.drop_column('shift', 'sales_data_until')
