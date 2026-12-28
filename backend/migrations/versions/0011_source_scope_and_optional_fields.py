"""Scope synced rows and cursors by source; let optional source fields be unknown (NULL)

Revision ID: 0011
Revises: 0010
"""
from alembic import op
import sqlalchemy as sa

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None

SYNCED = ['supplier', 'item', 'batch', 'stock_level', 'sale_line', 'purchase_line']
OPTIONAL = [('item', 'min_qty', sa.Integer()), ('item', 'sell_price', sa.Numeric(12, 2)),
            ('batch', 'unit_cost', sa.Numeric(12, 2))]


def upgrade() -> None:
    for table in SYNCED:
        op.add_column(table, sa.Column('source_key', sa.String(40), server_default='main', nullable=False))
        op.drop_constraint(f'{table}_source_id_key', table, type_='unique')
        op.create_unique_constraint(f'uq_{table}_source', table, ['source_key', 'source_id'])
    op.add_column('sync_cursor', sa.Column('source_key', sa.String(40), server_default='main', nullable=False))
    op.drop_constraint('sync_cursor_pkey', 'sync_cursor', type_='primary')
    op.create_primary_key('sync_cursor_pkey', 'sync_cursor', ['source_key', 'table_name'])
    op.add_column('sync_run', sa.Column('source_key', sa.String(40), server_default='main', nullable=False))
    op.add_column('sync_run', sa.Column('mapping_hash', sa.String(64)))
    for table, column, kind in OPTIONAL:
        op.alter_column(table, column, existing_type=kind, nullable=True)


def downgrade() -> None:
    bind = op.get_bind()
    for table, column, kind in OPTIONAL:
        # Refuse rather than invent a value for unknown data.
        if bind.execute(sa.text(f'SELECT count(*) FROM {table} WHERE {column} IS NULL')).scalar():
            raise RuntimeError(f'cannot downgrade: {table}.{column} has unknown values')
        op.alter_column(table, column, existing_type=kind, nullable=False)
    for table in SYNCED + ['sync_cursor']:
        if bind.execute(sa.text(f"SELECT count(*) FROM {table} WHERE source_key <> 'main'")).scalar():
            raise RuntimeError(f'cannot downgrade: {table} holds rows from another source')
    op.drop_column('sync_run', 'mapping_hash')
    op.drop_column('sync_run', 'source_key')
    op.drop_constraint('sync_cursor_pkey', 'sync_cursor', type_='primary')
    op.drop_column('sync_cursor', 'source_key')
    op.create_primary_key('sync_cursor_pkey', 'sync_cursor', ['table_name'])
    for table in SYNCED:
        op.drop_constraint(f'uq_{table}_source', table, type_='unique')
        op.create_unique_constraint(f'{table}_source_id_key', table, ['source_id'])
        op.drop_column(table, 'source_key')
