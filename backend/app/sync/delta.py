"""Delta pull: only rows changed since the cursor. Idempotent: running twice gives the same rows."""
from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import insert

from app.models import MODELS, SyncCursor

TABLE_ORDER = ["supplier", "item", "batch", "stock_level", "sale_line", "purchase_line"]


def upsert_rows(session, table: str, rows: list[dict]) -> None:
    """Insert or update by source_id."""
    if not rows:
        return
    model = MODELS[table]
    now = datetime.now(timezone.utc)
    values = [
        {**{k: v for k, v in r.items() if k != "_modified"}, "synced_at": now} for r in rows
    ]
    stmt = insert(model)
    update = {c: stmt.excluded[c] for c in values[0] if c != "source_id"}
    session.execute(
        stmt.on_conflict_do_update(index_elements=["source_id"], set_=update), values
    )


def delta_sync(session_factory, adapter, mapping, batch_size: int) -> dict[str, int]:
    """Pull new or changed rows for every table, in small batches. Returns rows pulled per table."""
    counts: dict[str, int] = {}
    for table in TABLE_ORDER:
        tm = mapping.tables[table]
        counts[table] = 0
        while True:
            with session_factory() as s:
                cur = s.get(SyncCursor, table)
                after = (cur.last_modified, cur.last_key) if cur else None
                rows = adapter.fetch_changed(tm, after, batch_size)
                if not rows:
                    break
                upsert_rows(s, table, rows)
                last = rows[-1]
                if cur is None:
                    cur = SyncCursor(table_name=table)
                    s.add(cur)
                cur.last_modified = last["_modified"]
                cur.last_key = last["source_id"]
                s.commit()
                counts[table] += len(rows)
            if len(rows) < batch_size:
                break
    return counts
