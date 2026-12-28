"""Nightly reconciliation: recheck the last N days, catch edits, returns and deleted invoices.

Re-pulls every dated row in the window and every item, batch, stock and supplier row (a change saved late in the
source can carry a time the fast poll has already passed), removes companion rows that no longer exist in the
source, then compares the sales total per day with the source. A mismatch fails the run.
"""
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select

from app.mapping import DATE_FIELD
from app.models import MODELS, SaleLine
from app.config import settings
from app.sync.delta import upsert_rows

WINDOW_TABLES = ["sale_line", "purchase_line"]
KEY_TABLES = ["supplier", "item", "batch", "stock_level"]
# A source that suddenly lacks most of a table is more likely broken than truly emptied: stop and ask.
MASS_DELETE_MIN_ROWS = 20


class SuspiciousDelete(Exception):
    def __init__(self, table: str, gone: int, have: int):
        self.detail = {"table": table, "would_remove": gone, "of": have}
        super().__init__(f"refusing to remove {gone} of {have} {table} rows missing from the source")


def _guard(table: str, gone: set, have: set) -> None:
    if len(have) >= MASS_DELETE_MIN_ROWS and len(gone) > len(have) / 2:
        raise SuspiciousDelete(table, len(gone), len(have))


def _pull_all(session_factory, adapter, mapping, counts: dict) -> None:
    for table in KEY_TABLES:
        if table not in mapping.tables:
            continue
        after, counts[table] = None, 0
        while rows := adapter.fetch_changed(table, mapping.tables[table], after, settings.sync_batch_size):
            with session_factory() as s:
                upsert_rows(s, table, rows)
                s.commit()
            counts[table] += len(rows)
            after = (rows[-1]["_modified"], rows[-1]["source_id"])
            if len(rows) < settings.sync_batch_size:
                break


def _remove_vanished(session_factory, adapter, mapping, counts: dict) -> None:
    for table in KEY_TABLES:
        if table not in mapping.tables:
            continue
        model = MODELS[table]
        with session_factory() as s:
            have = set(s.scalars(select(model.source_id)))
        source = adapter.fetch_keys(mapping.tables[table])  # read after ours, so new rows never look deleted
        gone = have - source
        if gone and not source:
            raise SuspiciousDelete(table, len(gone), len(have))
        _guard(table, gone, have)
        if gone:
            with session_factory() as s:
                s.execute(delete(model).where(model.source_id.in_(gone)))
                s.commit()
        counts[f"{table}_removed"] = len(gone)


class ReconciliationMismatch(Exception):
    def __init__(self, detail: dict):
        self.detail = detail
        days = ", ".join(d["day"] for d in detail["mismatched_days"])
        super().__init__(f"synced sales total differs from the source on: {days}")


def reconcile(
    session_factory, adapter, mapping, days: int = 7, as_of: date | None = None
) -> dict[str, int]:
    as_of = as_of or date.today()
    since = datetime.combine(as_of - timedelta(days=days), time.min)
    counts: dict[str, int] = {}

    _remove_vanished(session_factory, adapter, mapping, counts)
    _pull_all(session_factory, adapter, mapping, counts)

    for table in WINDOW_TABLES:
        if table not in mapping.tables:
            continue
        model = MODELS[table]
        date_col = getattr(model, DATE_FIELD[table])
        with session_factory() as s:
            have = set(s.scalars(select(model.source_id).where(date_col >= since)))
        rows = adapter.fetch_window(table, mapping.tables[table], since)  # read after ours, as above
        gone = have - {r["source_id"] for r in rows}
        _guard(table, gone, have)  # before anything is written
        with session_factory() as s:
            for i in range(0, len(rows), 500):
                upsert_rows(s, table, rows[i : i + 500])
            if gone:
                s.execute(delete(model).where(model.source_id.in_(gone)))
            s.commit()
        counts[table] = len(rows)
        counts[f"{table}_removed"] = len(gone)

    if "sale_line" not in mapping.tables:
        return counts
    source = adapter.daily_sales_totals(mapping.tables["sale_line"], since)
    with session_factory() as s:
        day = func.date(SaleLine.sold_at)
        synced = {
            r.day: Decimal(r.total)
            for r in s.execute(
                select(day.label("day"), func.sum(SaleLine.quantity * SaleLine.unit_price).label("total"))
                .where(SaleLine.sold_at >= since)
                .group_by(day)
            )
        }
    zero = Decimal("0")
    bad = [
        {"day": d.isoformat(), "source": str(source.get(d, zero)), "synced": str(synced.get(d, zero))}
        for d in sorted(set(source) | set(synced))
        if source.get(d, zero) != synced.get(d, zero)
    ]
    if bad:
        raise ReconciliationMismatch({"mismatched_days": bad})
    return counts
