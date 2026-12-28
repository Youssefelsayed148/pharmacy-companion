"""Phase 0: source behaviour the sync and rules must cope with."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal

import psycopg
from sqlalchemy import select

from app.models import Alert, Item, SaleLine, StockLevel
from app.rules.engine import run_rules
from app.sync.delta import delta_sync
from app.sync.reconcile import reconcile


def test_row_committed_late_with_an_old_modified_date_is_caught_by_reconciliation(world):
    """The fast poll only reads rows newer than its cursor, so this row needs the nightly check."""
    w = world
    delta_sync(w["sf"], w["adapter"], w["mapping"], 500)
    sold = datetime.combine(w["today"] - timedelta(days=2), time(9, 0))
    with psycopg.connect(w["admin_url"]) as conn:
        conn.execute('INSERT INTO "tbl_SalesLines" VALUES (999999, 999999, 1, NULL, 2, 5.00, %s, %s)',
                     (sold, datetime(2000, 1, 1)))

    def has_row():
        with w["sf"]() as s:
            return s.scalar(select(SaleLine.id).where(SaleLine.source_id == "999999")) is not None

    delta_sync(w["sf"], w["adapter"], w["mapping"], 500)
    assert not has_row()
    reconcile(w["sf"], w["adapter"], w["mapping"], 7, as_of=w["today"])
    assert has_row()


def test_shortage_with_no_known_cost_has_no_estimated_total(companion):
    sf = companion
    with sf() as s:
        s.add(Item(source_id="A", name="x", supplier_source_id="1", min_qty=10, sell_price=Decimal("10")))
        s.add(StockLevel(source_id="A", item_source_id="A", quantity=2))
        s.commit()
    run_rules(sf, date.today(), ["shortage"])
    with sf() as s:
        payload = s.scalars(select(Alert)).one().payload
    assert payload["suggested_qty"] == 8
    assert payload["est_unit_cost"] is None and payload["est_line_total"] is None
