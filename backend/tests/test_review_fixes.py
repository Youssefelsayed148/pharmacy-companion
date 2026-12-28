"""Mistakes found by the independent review of v2 phases 1-4. Each test failed before its fix. FAKE data only."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal as D

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.auth import create_user
from app.config import settings
from app.main import app
from app.models import Alert, Batch, Item, KpiSnapshot, OrderDraft, PurchaseLine, SaleLine, Shift, StockLevel, SyncRun
from app.reports import period as period_module
from app.reports.period import build_period, is_behind
from app.rules.common import daily_rate
from app.rules.demand import days_of_cover, unsold_by_batch
from app.rules.engine import run_rules
from app.sync import service
from app.sync.delta import delta_sync
from app.sync.reconcile import SuspiciousDelete, reconcile

from test_orders import ORDER, TODAY, buy, line, order, shop  # noqa: F401  (shop is a fixture)

PW = "correct-horse-battery"
_n = iter(range(1, 10_000))


def at(days_ago=0, hour=12):
    return datetime.combine(TODAY - timedelta(days=days_ago), time(hour))


def sale(s, item, qty, when, price="10"):
    n = f"r{next(_n)}"
    s.add(SaleLine(source_id=n, invoice_no=n, item_source_id=item, quantity=qty, unit_price=D(price), sold_at=when))


def item(s, sid, stock, min_qty=0, **kw):
    s.add(Item(source_id=sid, name=f"Item {sid}", min_qty=min_qty, sell_price=D("10"), **kw))
    s.add(StockLevel(source_id=sid, item_source_id=sid, quantity=stock))


def batch(s, sid, it, qty, expires_in, cost="2.00"):
    s.add(Batch(source_id=sid, item_source_id=it, batch_no=sid, expiry_date=TODAY + timedelta(days=expires_in),
                quantity=qty, unit_cost=None if cost is None else D(cost)))


# --- orders ---

def test_goods_go_to_the_order_that_replaced_a_late_one(shop):  # noqa: F811
    c = TestClient(app)
    first = int(order(c, request="request-A").headers["X-Order-Draft-Id"])
    with shop() as s:
        s.get(OrderDraft, first).approved_at -= timedelta(days=31)
        s.commit()
    run_rules(shop, TODAY, ORDER)
    order(c, request="request-B")
    with shop() as s:
        buy(s, "A", 30, "5.00")
        s.commit()
    run_rules(shop, TODAY, ORDER)
    assert [(o["state"], o["lines"][0]["received_qty"]) for o in c.get("/orders").json()] == [("received", 30), ("late", 0)]
    assert line(c)["on_order_qty"] == 0 and c.get("/orders/budget").json()["on_order"] == "0.00"


def test_a_closed_order_takes_nothing_that_arrives_later(shop):  # noqa: F811
    c = TestClient(app)
    first = order(c, request="request-A").headers["X-Order-Draft-Id"]
    with shop() as s:
        buy(s, "A", 10, "5.00")
        s.commit()
    c.post(f"/orders/{first}/close")
    order(c, qty=20, request="request-B")
    with shop() as s:
        buy(s, "A", 20, "5.00")
        s.commit()
    assert [(o["state"], o["lines"][0]["received_qty"]) for o in c.get("/orders").json()] == [("received", 20), ("closed", 10)]


def test_an_order_that_was_filled_in_time_keeps_its_goods_when_it_gets_old(shop):  # noqa: F811
    c = TestClient(app)
    first = int(order(c, qty=20, request="request-A").headers["X-Order-Draft-Id"])
    second = int(order(c, qty=10, request="request-B", on_order=20).headers["X-Order-Draft-Id"])
    with shop() as s:
        for oid, ago in ((first, 35), (second, 20)):
            s.get(OrderDraft, oid).approved_at -= timedelta(days=ago)
        buy(s, "A", 20, "5.00", TODAY - timedelta(days=18))
        s.commit()
    assert [(o["id"], o["lines"][0]["received_qty"]) for o in c.get("/orders").json()] == [(second, 0), (first, 20)]


def test_free_goods_do_not_make_an_order_free(shop):  # noqa: F811
    with shop() as s:
        buy(s, "A", 5, "0.00", TODAY - timedelta(days=39))
        s.commit()
    run_rules(shop, TODAY, ORDER)
    assert line(TestClient(app))["est_line_total"] == "150.00"


# --- stock and rules ---

def test_expired_units_do_not_hide_a_shortage(companion):
    with companion() as s:
        item(s, "A", 100, min_qty=10); batch(s, "old", "A", 95, -5)  # 5 units can still be sold
        sale(s, "A", 60, at(30))                                     # 2 a day
        s.commit()
    run_rules(companion, TODAY)
    with companion() as s:
        p = s.scalar(select(Alert).where(Alert.key == "shortage:A")).payload
    assert (p["stock"], p["expired_qty"], p["days_of_cover"], p["suggested_qty"]) == (5, 95, 2, 29)  # 2 x 17 - 5
    c = TestClient(app)
    row = c.get("/stock").json()["items"][0]
    assert (row["stock"], row["health"], row["days_of_cover"]) == (100, "low", 2)
    assert (c.get("/items/A").json()["expired_qty"], c.get("/items/A").json()["days_of_cover"]) == (95, 2)


def test_stock_rows_of_one_item_are_added_up(companion):
    with companion() as s:
        item(s, "W", 3, min_qty=10)
        s.add(StockLevel(source_id="w2", item_source_id="W", quantity=50))
        s.commit()
    run_rules(companion, TODAY, ["shortage"])
    assert TestClient(app).get("/alerts").json() == []


def test_demand_is_not_rounded_down():
    assert unsold_by_batch([("b", 10, 30)], daily_rate(10, 30)) == {"b": 0}
    assert days_of_cover(10, daily_rate(10, 7)) == 7


def test_unknown_values_are_not_zero(companion):
    with companion() as s:
        item(s, "A", 40)                                                 # stock without any batch row
        item(s, "B", 40); batch(s, "b", "B", 40, 20, None)               # cost not known
        item(s, "C", 40); batch(s, "c", "C", 40, 500, "0")               # cost never typed in
        sale(s, "A", 1, at(9))                                           # 9 days of history
        s.commit()
    run_rules(companion, TODAY)
    c = TestClient(app)
    assert {r["name"]: r["value"] for r in c.get("/stock").json()["items"]} == {"Item A": None, "Item B": None, "Item C": None}
    summary = c.get("/alerts/summary").json()
    assert summary["expiring_by_horizon"]["30"]["value_at_risk"] is None and summary["expiring_value"] is None
    assert summary["dead_stock"]["known"] is False and summary["dead_stock"]["items"] == 0  # 90 days are needed
    assert c.get("/items/C").json()["margin_pct"] is None
    with companion() as s:
        assert s.scalar(select(KpiSnapshot.value).where(KpiSnapshot.key == "expiring_value")) is None


def test_a_returning_alert_has_no_old_assignee(companion):
    with companion() as s:
        item(s, "A", 1, min_qty=10)
        s.commit()
    run_rules(companion, TODAY, ["shortage"])
    c = TestClient(app)
    c.post(f"/alerts/{c.get('/alerts').json()[0]['id']}/actions", json={"action": "assigned", "assignee": "local"})
    assert c.get("/alerts").json()[0]["assignee"] == "local"
    for quantity in (50, 1):
        with companion() as s:
            s.scalar(select(StockLevel)).quantity = quantity
            s.commit()
        run_rules(companion, TODAY, ["shortage"])
    assert c.get("/alerts").json()[0]["assignee"] is None


# --- what a cashier can see ---

def test_cashier_cannot_piece_together_the_sales_of_an_open_shift(companion, monkeypatch):
    monkeypatch.setattr(settings, "auth_required", True)
    clients = {}
    for name, role in (("cash1", "cashier"), ("owner1", "owner")):
        create_user(name, PW, role)
        clients[role] = TestClient(app)
        clients[role].post("/auth/login", json={"username": name, "password": PW})
    with companion() as s:
        item(s, "A", 5, min_qty=99)
        s.add(PurchaseLine(source_id="p", purchase_no="1", item_source_id="A", quantity=1, unit_cost=D("4"), purchased_at=at(40)))
        s.add(Shift(status="open", opened_at=at(1, 18), opening_float=D(100)))     # runs past midnight
        sale(s, "A", 3, at(2)); sale(s, "A", 50, at(1, 20)); sale(s, "A", 7, at(0, 0))
        s.add(SyncRun(kind="reconcile", status="failed", started_at=datetime.now(timezone.utc),
                      detail={"mismatched_days": [{"day": TODAY.isoformat(), "source": "70.00", "synced": "60.00"}]}))
        s.commit()
    run_rules(companion, TODAY, ORDER)
    cashier, owner = clients["cashier"], clients["owner"]
    assert [x["total"] for x in cashier.get("/sales/overview").json()["series"][-3:]] == ["30.00", None, None]
    assert [x["units"] for x in cashier.get("/items/A").json()["sales_14d"][-3:]] == [3, None, None]
    assert [x["units"] for x in owner.get("/items/A").json()["sales_14d"][-3:]] == [3, 50, 7]
    assert cashier.get("/sync/status").json()["last_reconcile"]["detail"] is None
    assert owner.get("/sync/status").json()["last_reconcile"]["detail"]
    assert "est_unit_cost" not in cashier.get("/alerts?kind=shortage").json()[0]["payload"]
    assert owner.get("/alerts?kind=shortage").json()[0]["payload"]["est_unit_cost"] == "4.00"


def test_switched_off_parts_stay_silent(companion, monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "x")
    monkeypatch.setattr(settings, "telegram_chat_id", "y")
    monkeypatch.setattr("app.notify.telegram._call", lambda *a: pytest.fail("a message was sent"))
    with companion() as s:
        item(s, "A", 5); sale(s, "A", 7, at(9))
        s.commit()
    c = TestClient(app)
    c.put("/features", json={"orders": False, "telegram": False})
    assert c.get("/assistant/ask?q=order").status_code == 404
    assert c.post("/notifications/telegram/daily").status_code == 404
    assert c.get("/notifications/status").json()["telegram_configured"] is False
    c.put("/features", json={"sales": False})
    detail = c.get("/items/A").json()
    assert detail["units_30d"] is None and detail["sales_14d"] == []


# --- reports ---

def test_a_running_period_is_compared_up_to_the_same_moment(companion, monkeypatch):
    now = datetime(2026, 12, 1, 9, 0, 5)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now if tz is None else now.astimezone(tz)

    monkeypatch.setattr(period_module, "datetime", Clock)
    with companion() as s:
        for n in range(91):  # one sale of 1000 at 15:00 every day, up to 30 November
            sale(s, "A", 1, datetime(2026, 9, 1, 15) + timedelta(days=n), "1000")
        s.add(SyncRun(kind="delta", status="ok", started_at=datetime.now(timezone.utc), finished_at=now.astimezone()))
        s.commit()
        month, week = (build_period(s, p, date(2026, 12, 1)) for p in ("month", "week"))
    # 1 December at 09:00 against 1 November at 09:00: nothing sold yet on either day, so no percentage and no alarm
    assert (month["previous"]["net"], month["previous"]["change_pct"], month["unusual"]) == ("0.00", None, [])
    assert (week["sales"]["net"], week["previous"]["net"], week["previous"]["change_pct"]) == ("6000.00", "6000.00", 0.0)
    assert week["previous"]["until"] == "2026-11-24T09:00:05"


def test_days_that_were_not_read_are_unknown(companion):
    with companion() as s:
        sale(s, "A", 1, at(4))
        s.add(SyncRun(kind="delta", status="ok", started_at=at(2).astimezone(), finished_at=at(2).astimezone()))
        s.commit()
        r = build_period(s, "week", TODAY)
        assert [x["total"] for x in r["series"]] == [None, None, "10.00", "0.00", "0.00", None, None]
        r = build_period(s, "week", TODAY - timedelta(days=10))
    assert r["sales"]["net"] is None and r["sales"]["invoices"] is None  # before the first known sale


def test_the_slower_night_reading_is_not_late():
    night, day = datetime(2026, 6, 1, 2), datetime(2026, 6, 1, 12)
    assert not is_behind(night - timedelta(seconds=settings.sync_night_seconds), night)
    assert is_behind(day - timedelta(seconds=settings.sync_night_seconds), day)


# --- reading the source ---

def count(sf, model=SaleLine, *where):
    with sf() as s:
        return s.scalar(select(func.count()).select_from(model).where(*where))


def test_reconcile_refuses_to_empty_the_sales(world):
    w = world
    delta_sync(w["sf"], w["adapter"], w["mapping"], 500)
    before = count(w["sf"])
    with psycopg.connect(w["admin_url"]) as conn:
        conn.execute('DELETE FROM "tbl_SalesLines"')
    with pytest.raises(SuspiciousDelete):
        reconcile(w["sf"], w["adapter"], w["mapping"], 7)
    assert count(w["sf"]) == before


def test_reconcile_keeps_a_sale_that_arrives_meanwhile_and_repairs_missed_rows(world, monkeypatch):
    w = world
    sf, adapter = w["sf"], w["adapter"]
    delta_sync(sf, adapter, w["mapping"], 500)
    with psycopg.connect(w["admin_url"]) as conn:  # saved late: its time is before what was already read
        conn.execute('UPDATE "tbl_Stock" SET "QtyNow" = 7777, "LastMod" = "LastMod" - interval \'1 second\' WHERE "ItemCode" = 1')
    delta_sync(sf, adapter, w["mapping"], 500)
    real = adapter.fetch_window

    def window(table, tm, since):
        rows = real(table, tm, since)
        if table == "sale_line":  # another process stores a new sale after the window was read
            with sf() as s:
                sale(s, "1", 1, datetime.now())
                s.commit()
        return rows

    monkeypatch.setattr(adapter, "fetch_window", window)
    with pytest.raises(Exception, match="differs from the source"):  # the made-up sale is not in the source
        reconcile(sf, adapter, w["mapping"], 7)
    assert count(sf, SaleLine, SaleLine.source_id.like("r%")) == 1
    with sf() as s:
        assert s.scalar(select(StockLevel.quantity).where(StockLevel.item_source_id == "1")) == 7777


def test_a_second_process_waits_for_the_running_sync(world):
    import threading
    done = threading.Event()
    with world["sf"]() as other:
        other.execute(select(func.pg_advisory_xact_lock(service.SYNC_LOCK)))
        t = threading.Thread(target=lambda: (service.run_delta(), done.set()))
        t.start()
        assert not done.wait(1.5)
    assert done.wait(30)
    t.join()


def test_source_check_notices_a_wrong_time_zone(world, monkeypatch):
    from app.adapters.postgres import PostgresAdapter
    monkeypatch.setattr(PostgresAdapter, "clock", lambda self: datetime.now() + timedelta(hours=2))
    r = TestClient(app).post("/source/check").json()
    assert r["ok"] is False and r["clock_off_minutes"] == 120
