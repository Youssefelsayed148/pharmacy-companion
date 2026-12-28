"""Money logic behind the screens, checked against numbers worked out by hand."""
import csv
import io
from datetime import date, datetime, time, timedelta
from decimal import Decimal

import psycopg
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models import Item, OrderDraft, PurchaseLine, ReportRun, SaleLine, Supplier

TODAY = date.today()


def D(s):
    return Decimal(s)


def sale(s, n, day, qty, price, invoice=None):
    s.add(SaleLine(source_id=f"s{n}", invoice_no=invoice or str(n), item_source_id="A", batch_source_id=None,
                   quantity=qty, unit_price=D(price), sold_at=datetime.combine(day, time(10, 0))))


def test_sales_overview_change_versus_same_weekday_last_week(companion):
    sf = companion
    last_week = TODAY - timedelta(days=7)
    with sf() as s:
        # Today: 3 x 10.00 + 2 x 5.50 = 41.00, minus a return of 1 x 10.00 = 31.00 (3 lines, 2 invoices).
        sale(s, 1, TODAY, 3, "10.00", "i1"); sale(s, 2, TODAY, 2, "5.50", "i1"); sale(s, 3, TODAY, -1, "10.00", "i2")
        # Same weekday last week: 4 x 12.50 = 50.00. Other days must not leak in.
        sale(s, 4, last_week, 4, "12.50")
        sale(s, 5, last_week - timedelta(days=1), 100, "1.00")
        s.commit()
    ov = TestClient(app).get("/sales/overview").json()
    assert ov["today"] == {"date": TODAY.isoformat(), "total": "31.00", "lines": 3, "invoices": 2}
    assert ov["same_day_last_week"] == {"date": last_week.isoformat(), "total": "50.00"}
    assert ov["change_pct"] == -38.0  # (31 - 50) / 50
    assert len(ov["series"]) == 14 and ov["series"][-1] == {"date": TODAY.isoformat(), "total": "31.00"}
    assert ov["series"][-8]["total"] == "50.00" and ov["series"][-9]["total"] == "100.00"
    assert ov["target_pct"] is None and ov["daily_target"] is None

    client = TestClient(app)  # a daily target of 62.00 puts today at 50 %
    assert client.put("/settings", json={"daily_target": "62"}).json()["daily_target"] == "62"
    assert client.get("/sales/overview").json()["target_pct"] == 50.0
    assert client.put("/settings", json={"daily_target": "-1"}).status_code == 422

    with sf() as s:  # nothing sold a week ago: no percentage, not a division by zero
        for row in s.scalars(select(SaleLine).where(SaleLine.sold_at < datetime.combine(TODAY, time.min))):
            s.delete(row)
        s.commit()
    assert client.get("/sales/overview").json()["change_pct"] is None


def test_order_approval_csv_totals_and_stored_total(companion):
    sf = companion
    with sf() as s:
        s.add(Supplier(source_id="7", name="Fake Supplier 07"))
        for sid, name, cost in (("1", "Item one", "6.50"), ("2", "Item two", "1.25"), ("3", "No cost", None), ("4", "Zero", "9.99")):
            s.add(Item(source_id=sid, name=name, supplier_source_id="7"))
            if cost:
                s.add(PurchaseLine(source_id=sid, purchase_no=sid, item_source_id=sid, supplier_source_id="7", quantity=1,
                                   unit_cost=D(cost), purchased_at=datetime.combine(TODAY - timedelta(days=9), time(9))))
        s.commit()
    body = {"request_id": "request-1", "supplier_source_id": "7", "actor": "test", "lines": [
        {"item_source_id": "1", "item_name": "Item one", "qty": 30, "est_unit_cost": "6.50"},   # 195.00
        {"item_source_id": "2", "item_name": "Item two", "qty": 3, "est_unit_cost": "1.25"},    # 3.75
        {"item_source_id": "3", "item_name": "No cost", "qty": 5, "est_unit_cost": None},        # no total
        {"item_source_id": "4", "item_name": "Zero", "qty": 0, "est_unit_cost": "9.99"},         # skipped
    ]}
    client = TestClient(app)
    res = client.post("/orders/approve", json=body)
    rows = list(csv.reader(io.StringIO(res.text)))
    assert rows[0] == ["supplier", "item", "qty", "est_unit_cost", "est_line_total"]
    assert rows[1:] == [["Fake Supplier 07", "Item one", "30", "6.50", "195.00"],
                        ["Fake Supplier 07", "Item two", "3", "1.25", "3.75"],
                        ["Fake Supplier 07", "No cost", "5", "", ""]]
    with sf() as s:
        draft = s.get(OrderDraft, int(res.headers["X-Order-Draft-Id"]))
        assert (draft.total, draft.status, draft.actor) == (D("198.75"), "approved", "local")  # the actor is the logged-in user, not text from the request
    body["lines"][0]["qty"] = -1
    assert client.post("/orders/approve", json=body).status_code == 422


def test_daily_report_totals_equal_the_source_sales_for_the_day(world):
    w = world
    from app.sync.delta import delta_sync
    delta_sync(w["sf"], w["adapter"], w["mapping"], 200)
    day = w["today"] - timedelta(days=1)
    start, end = datetime.combine(day, time.min), datetime.combine(day + timedelta(days=1), time.min)
    with psycopg.connect(w["admin_url"]) as conn:
        source_total, source_lines = conn.execute(
            'SELECT COALESCE(SUM("Qty" * "UnitPrc"), 0), COUNT(*) FROM "tbl_SalesLines" '
            'WHERE "SaleDt" >= %s AND "SaleDt" < %s', (start, end)).fetchone()
    client = TestClient(app)
    report = client.get(f"/reports/daily?date={day.isoformat()}").json()
    assert Decimal(report["sales_total"]) == source_total and report["lines"] == source_lines
    pdf = client.get(f"/reports/daily.pdf?date={day.isoformat()}")
    assert pdf.content.startswith(b"%PDF")
    with w["sf"]() as s:
        assert s.scalars(select(ReportRun)).one().status == "ok"
