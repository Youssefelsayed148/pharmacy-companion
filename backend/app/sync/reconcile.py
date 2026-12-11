"""Nightly reconciliation: recheck the last N days, catch edits, returns and deleted invoices.

Re-pulls every dated row in the window, removes companion rows that no longer exist in the
source, then compares the sales total per day with the source. A mismatch fails the run.
"""
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select

from app.mapping import DATE_FIELD
from app.models import MODELS, SaleLine
from app.sync.delta import upsert_rows

WINDOW_TABLES = ["sale_line", "purchase_line"]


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

    for table in WINDOW_TABLES:
        model = MODELS[table]
        date_col = getattr(model, DATE_FIELD[table])
        rows = adapter.fetch_window(table, mapping.tables[table], since)
        source_ids = {r["source_id"] for r in rows}
        with session_factory() as s:
            for i in range(0, len(rows), 500):
                upsert_rows(s, table, rows[i : i + 500])
            have = set(s.scalars(select(model.source_id).where(date_col >= since)))
            gone = have - source_ids
            if gone:
                s.execute(delete(model).where(model.source_id.in_(gone)))
            s.commit()
        counts[table] = len(rows)
        counts[f"{table}_removed"] = len(gone)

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
