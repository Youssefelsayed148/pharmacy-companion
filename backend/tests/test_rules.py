"""Money logic, checked against numbers worked out by hand on small seeded data."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models import Alert, Batch, Item, PurchaseLine, SaleLine, Setting, StockLevel
from app.rules.engine import apply_action, run_rules

AS_OF = date(2026, 6, 15)


def D(s):
    return Decimal(s)


def at(days_before: int, hour: int = 12) -> datetime:
    return datetime.combine(AS_OF - timedelta(days=days_before), time(hour))


def add_item(s, sid, name="x", min_qty=0, supplier="1"):
    s.add(Item(source_id=sid, name=name, supplier_source_id=supplier, min_qty=min_qty, sell_price=D("10")))


def add_sale(s, n, item, qty, when):
    s.add(SaleLine(source_id=f"s{n}", invoice_no=str(n), item_source_id=item, batch_source_id=None,
                   quantity=qty, unit_price=D("10"), sold_at=when))


def add_batch(s, sid, item, qty, cost, expires_in):
    s.add(Batch(source_id=sid, item_source_id=item, batch_no=sid, expiry_date=AS_OF + timedelta(days=expires_in),
                quantity=qty, unit_cost=D(cost)))


def alerts_by_key(sf):
    with sf() as s:
        return {a.key: a for a in s.scalars(select(Alert))}


def test_expiry_value_windows_and_likely_unsold(companion):
    sf = companion
    with sf() as s:
        add_item(s, "A"); add_item(s, "B")
        # Item A: 33 sold and 3 returned in the 30 days before AS_OF = 30 net, so 1 per day.
        # Sales outside the window (on AS_OF itself, 31 days back) must not count.
        add_sale(s, 1, "A", 33, at(10)); add_sale(s, 2, "A", -3, at(5))
        add_sale(s, 3, "A", 100, at(0)); add_sale(s, 4, "A", 100, at(31))
        add_sale(s, 5, "B", 10, at(3))  # 10 in 30 days = 1/3 per day
        add_batch(s, "b1", "A", 50, "2.00", 20)   # horizon 30: value 100.00, unsold ceil(50-20)=30 -> 60.00
        add_batch(s, "b2", "A", 10, "3.00", 45)   # horizon 60: value 30.00, unsold max(0,10-45)=0
        add_batch(s, "b3", "A", 5, "4.00", 90)    # horizon 90 (boundary): value 20.00, sells in time
        add_batch(s, "b4", "A", 9, "1.00", 91)    # beyond 90: no alert
        add_batch(s, "b5", "A", 4, "1.50", -1)    # expired: value 6.00, all 4 unsold -> 6.00
        add_batch(s, "b6", "A", 0, "9.00", 10)    # no stock: no alert
        add_batch(s, "b7", "B", 10, "1.00", 10)   # 10 - 10/3 = 6.667 -> ceil 7 -> 7.00
        add_batch(s, "b8", "A", 1, "5.00", 30)    # horizon 30 boundary (30 days exactly)
        s.commit()
    run_rules(sf, AS_OF, ["expiry"])
    a = alerts_by_key(sf)
    assert set(a) == {"expiry:b1", "expiry:b2", "expiry:b3", "expiry:b5", "expiry:b7", "expiry:b8"}
    expect = {  # key: (horizon, value at risk, likely unsold value, verdict)
        "expiry:b1": (30, "100.00", "60.00", "likely_unsold"),
        "expiry:b2": (60, "30.00", "0.00", "sells_in_time"),
        "expiry:b3": (90, "20.00", "0.00", "sells_in_time"),
        "expiry:b5": (0, "6.00", "6.00", "expired"),
        "expiry:b7": (30, "10.00", "7.00", "likely_unsold"),
        "expiry:b8": (30, "5.00", "0.00", "sells_in_time"),
    }
    for key, (horizon, value, unsold, verdict) in expect.items():
        assert (a[key].horizon, a[key].value_at_risk, a[key].likely_unsold_value, a[key].payload["verdict"]) == (
            horizon, D(value), D(unsold), verdict), key


def test_reorder_quantity_and_estimated_cost(companion):
    sf = companion
    with sf() as s:
        add_item(s, "A", min_qty=10); add_item(s, "B", min_qty=20); add_item(s, "C", min_qty=10)
        add_item(s, "D", min_qty=10); add_item(s, "E", min_qty=1)
        for sid, stock in (("A", 4), ("B", 5), ("C", 10), ("D", 11), ("E", 0)):
            s.add(StockLevel(source_id=sid, item_source_id=sid, quantity=stock))
        add_sale(s, 9, "D", 1, at(40))   # makes the sales history longer than the 30-day window
        add_sale(s, 1, "A", 60, at(10))  # rate 2/day
        add_sale(s, 2, "B", 3, at(10))   # rate 0.1/day
        add_sale(s, 6, "E", 3, at(10))   # rate 0.1/day
        for n, (cost, days) in enumerate((("5.00", 40), ("6.50", 10))):  # latest purchase wins
            s.add(PurchaseLine(source_id=f"p{n}", purchase_no="1", item_source_id="A", batch_source_id=None,
                               supplier_source_id="1", quantity=1, unit_cost=D(cost), purchased_at=at(days)))
        s.commit()
    run_rules(sf, AS_OF, ["shortage"])
    a = alerts_by_key(sf)
    # A: ceil(2 x (3+14)) = 34, minus stock 4 = 30.   B: ceil(0.1 x 17) = 2, minus 5 < 0, so the
    # minimum floor applies: 20 - 5 = 15.   C is exactly at its minimum and D is above it: no alert.
    assert set(a) == {"shortage:A", "shortage:B", "shortage:E"}
    assert a["shortage:E"].payload["suggested_qty"] == 2  # E: ceil(0.1 x 17) = ceil(1.7) = 2, above its minimum floor of 1
    assert a["shortage:A"].payload["suggested_qty"] == 30
    assert a["shortage:A"].payload["est_unit_cost"] == "6.50"
    assert a["shortage:A"].payload["est_line_total"] == "195.00"
    assert a["shortage:B"].payload["suggested_qty"] == 15
    with sf() as s:  # the lead time and cover days are settings, not code
        s.add(Setting(key="cover_days", value=7)); s.commit()
    run_rules(sf, AS_OF, ["shortage"])
    assert alerts_by_key(sf)["shortage:A"].payload["suggested_qty"] == 16  # ceil(2 x 10) - 4
    assert alerts_by_key(sf)["shortage:E"].payload["suggested_qty"] == 1  # ceil(0.1 x 10) = 1


def test_dead_stock_cutoff(companion):
    sf = companion
    with sf() as s:
        for sid in "ABCDEF":
            add_item(s, sid)
        add_batch(s, "a1", "A", 5, "2.00", 200); add_batch(s, "a2", "A", 3, "4.00", 200)  # 10 + 12 = 22.00
        for sid in "BCDEF":
            add_batch(s, f"{sid}1", sid, 1, "1.00", 200)
        add_sale(s, 1, "A", 1, at(91))    # last sale 91 days ago: dead
        add_sale(s, 2, "B", 1, at(90, 0))  # exactly at the start of the 90-day window: not dead
        add_sale(s, 3, "C", -2, at(5))     # only a return in the window: dead
        add_sale(s, 4, "D", 1, at(10))     # recent sale: not dead
        # E: never sold, but first bought 20 days ago: newly stocked, skipped. F: never sold, no purchases: dead.
        s.add(PurchaseLine(source_id="p1", purchase_no="1", item_source_id="E", batch_source_id=None,
                           supplier_source_id="1", quantity=1, unit_cost=D("1"), purchased_at=at(20)))
        s.commit()
    run_rules(sf, AS_OF, ["dead_stock"])
    a = alerts_by_key(sf)
    assert set(a) == {"dead_stock:A", "dead_stock:C", "dead_stock:F"}
    assert a["dead_stock:A"].value_at_risk == D("22.00")


def test_alerts_are_idempotent_and_staff_actions_survive(companion):
    sf = companion
    with sf() as s:
        add_item(s, "A"); add_batch(s, "b1", "A", 10, "2.00", 10); add_batch(s, "b2", "A", 50, "2.00", 10)
        s.commit()
    run_rules(sf, AS_OF, ["expiry"])
    first = {k: a.id for k, a in alerts_by_key(sf).items()}
    second_run = run_rules(sf, AS_OF, ["expiry"])
    assert {k: a.id for k, a in alerts_by_key(sf).items()} == first
    assert second_run["expiry"]["new"] == 0

    with sf() as s:
        apply_action(s, first["expiry:b1"], "done", actor="test")
        apply_action(s, first["expiry:b2"], "postponed", snoozed_until=datetime.now(timezone.utc) + timedelta(days=1))
    run_rules(sf, AS_OF, ["expiry"])
    a = alerts_by_key(sf)
    assert a["expiry:b1"].status == "handled"            # stays handled while the condition is true
    client = TestClient(app)
    ids = [x["id"] for x in client.get("/alerts").json()]
    assert ids == []                                        # b1 handled, b2 snoozed: nothing open

    with sf() as s:  # condition clears, then returns
        s.execute(select(Batch).where(Batch.source_id == "b1")).scalar_one().quantity = 0
        s.commit()
    run_rules(sf, AS_OF, ["expiry"])
    assert alerts_by_key(sf)["expiry:b1"].status == "resolved"
    with sf() as s:
        s.execute(select(Batch).where(Batch.source_id == "b1")).scalar_one().quantity = 10
        s.commit()
    run_rules(sf, AS_OF, ["expiry"])
    assert alerts_by_key(sf)["expiry:b1"].status == "open"

    ranked = client.get("/alerts").json()  # b2 is still snoozed; b1 reopened
    assert [x["batch_source_id"] for x in ranked] == ["b1"]
    all_open = client.get("/alerts?status=handled").json() + ranked
    assert all(Decimal(x["value_at_risk"]) > 0 for x in all_open)
