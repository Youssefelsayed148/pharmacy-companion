"""v2 Phase 2: demand shared between batches, stockout risk, overstock, planning values. Worked out by hand."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal as D
from random import Random

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models import Alert, Batch, Item, SaleLine, StockLevel
from app.rules.demand import backtest, days_of_cover, unsold_by_batch
from app.rules.engine import run_rules

TODAY = date.today()


def sale(s, n, item, qty, days_ago):
    s.add(SaleLine(source_id=f"s{n}", invoice_no=str(n), item_source_id=item, batch_source_id=None, quantity=qty,
                   unit_price=D("10"), sold_at=datetime.combine(TODAY - timedelta(days=days_ago), time(12))))


def item(s, sid, stock, min_qty=0, **kw):
    s.add(Item(source_id=sid, name=f"Item {sid}", supplier_source_id="1", min_qty=min_qty, sell_price=D("10"), **kw))
    s.add(StockLevel(source_id=sid, item_source_id=sid, quantity=stock))


def batch(s, sid, it, qty, expires_in, cost="2.00"):
    s.add(Batch(source_id=sid, item_source_id=it, batch_no=sid, expiry_date=TODAY + timedelta(days=expires_in),
                quantity=qty, unit_cost=None if cost is None else D(cost)))


def alerts(sf):
    with sf() as s:
        return {a.key: a for a in s.scalars(select(Alert).where(Alert.status == "open"))}


def test_batches_share_one_demand_earliest_expiry_first():
    # 2 a day. By day 10: 20 sold, all from b1 (of 15) then b2 (5). By day 20: 40 in total, so b2 gets 20 more: 25.
    # By day 30: 60 in total, 40 already taken, so b3 sells 20 of 50. The expired batch sells nothing and takes nothing.
    got = unsold_by_batch([("b3", 50, 30), ("b1", 15, 10), ("b2", 25, 20), ("old", 7, -1)], D(2))
    assert got == {"old": 7, "b1": 0, "b2": 0, "b3": 30}
    # Judged alone each of two equal batches would sell in time (20 units by day 10); together only one does.
    assert unsold_by_batch([("x", 20, 10), ("y", 20, 10)], D(2)) == {"x": 0, "y": 20}
    # An unknown pace stays unknown, except for stock that has already expired.
    assert unsold_by_batch([("a", 5, 10), ("old", 3, -2)], None) == {"old": 3, "a": None}


def test_allocated_sales_never_exceed_demand():
    rnd = Random(1)
    for _ in range(500):
        rate = D(rnd.randint(0, 80)) / D(30)
        batches = [(str(i), rnd.randint(1, 60), rnd.randint(-10, 120)) for i in range(rnd.randint(1, 6))]
        unsold = unsold_by_batch(batches, rate)
        assert all(0 <= unsold[k] <= q for k, q, _ in batches)
        for limit in {d for _, _, d in batches if d >= 0}:  # at every expiry date, not only the last
            assert sum(q - unsold[k] for k, q, d in batches if d <= limit) <= rate * limit


def test_expiry_alert_and_item_drawer_agree(companion):
    with companion() as s:
        item(s, "A", 40)
        sale(s, 1, "A", 60, 30)  # 60 in 30 days = 2 a day
        batch(s, "x", "A", 20, 10); batch(s, "y", "A", 20, 10)
        s.commit()
    run_rules(companion, TODAY, ["expiry"])
    a = alerts(companion)
    assert (a["expiry:x"].likely_unsold_value, a["expiry:y"].likely_unsold_value) == (D("0"), D("40.00"))
    assert a["expiry:y"].value_at_risk == D("40.00")  # exposure is a separate figure
    drawer = {b["batch_source_id"]: b["likely_unsold_units"]
              for b in TestClient(app).get("/items/A").json()["batches"]}
    assert drawer == {"x": 0, "y": 20}


def test_too_little_sales_history_is_unknown_and_short_history_is_not_diluted(companion):
    with companion() as s:
        item(s, "A", 10); batch(s, "x", "A", 10, 20); sale(s, 1, "A", 6, 3)
        s.commit()
    run_rules(companion, TODAY, ["expiry"])
    a = alerts(companion)["expiry:x"]
    soon = TestClient(app).get("/alerts/summary").json()["expiring_by_horizon"]["30"]
    assert soon["likely_unsold_value"] is None and soon["unsold_unknown"] == 1  # unknown, not zero
    assert a.likely_unsold_value is None and a.payload["verdict"] == "unknown" and a.payload["daily_rate"] is None
    with companion() as s:
        sale(s, 2, "A", 4, 10)  # now 10 days of history and 10 units: 1 a day, not 10/30
        s.commit()
    run_rules(companion, TODAY, ["expiry"])
    assert alerts(companion)["expiry:x"].payload["daily_rate"] == "1.000"


def test_stockout_risk_and_overstock(companion):
    with companion() as s:
        # lead time 3 days, overstock limit 120 days (placeholders)
        item(s, "R", 9, min_qty=5); sale(s, 1, "R", 90, 30)      # 3 a day, 9 left = 3 days: risk
        item(s, "S", 12, min_qty=5); sale(s, 2, "S", 90, 30)     # 4 days: no risk
        item(s, "L", 2, min_qty=5); sale(s, 3, "L", 90, 30)      # below minimum: shortage, not both
        item(s, "O", 200, min_qty=5); sale(s, 4, "O", 30, 30)    # 1 a day, 200 days: 80 too many
        batch(s, "o1", "O", 100, 300, "1.00"); batch(s, "o2", "O", 100, 300, "3.00")  # average cost 2.00
        item(s, "N", 500, min_qty=5)                             # never sells: dead stock, not overstock
        s.commit()
    run_rules(companion, TODAY, ["shortage", "stockout_risk", "overstock"])
    a = alerts(companion)
    assert set(a) == {"stockout_risk:R", "shortage:L", "overstock:O"}
    assert a["stockout_risk:R"].payload["suggested_qty"] == 42  # 3 x (3 + 14) - 9
    assert a["overstock:O"].payload["excess_units"] == 80 and a["overstock:O"].value_at_risk == D("160.00")
    assert days_of_cover(None, D(1)) is None and days_of_cover(5, D(0)) is None


def test_item_rule_replaces_the_minimum_and_is_checked(companion):
    with companion() as s:
        item(s, "A", 8, min_qty=5, barcode="2900000000017"); sale(s, 1, "A", 1, 30)
        s.commit()
    client = TestClient(app)
    assert client.put("/items/A/rule", json={"reorder_point": 10}).status_code == 200
    a = alerts(companion)["shortage:A"].payload
    assert a["min_qty"] == 10 and a["reorder_point_set"] is True and a["suggested_qty"] == 2
    detail = client.get("/items/A").json()
    assert (detail["min_qty"], detail["source_min_qty"]) == (10, 5)
    assert client.put("/items/A/rule", json={"pack_size": 0}).status_code == 422
    assert client.put("/items/nope/rule", json={}).status_code == 404
    assert [i["item_source_id"] for i in client.get("/search?q=2900000000017").json()["items"]] == ["A"]


def test_handled_outcome_is_kept_and_expired_stock_cannot_be_discounted(companion):
    with companion() as s:
        item(s, "A", 10); batch(s, "old", "A", 5, -1); batch(s, "new", "A", 5, 10); sale(s, 1, "A", 1, 30)
        s.commit()
    run_rules(companion, TODAY, ["expiry"])
    a, client = alerts(companion), TestClient(app)
    old, new = a["expiry:old"].id, a["expiry:new"].id
    assert client.post(f"/alerts/{old}/actions", json={"action": "done", "outcome": "discounted"}).status_code == 422
    assert client.post(f"/alerts/{new}/actions", json={"action": "done", "outcome": "nonsense"}).status_code == 422
    assert client.post(f"/alerts/{old}/actions", json={"action": "done", "outcome": "written_off"}).status_code == 200
    assert [(h["action"], h["outcome"], h["actor"]) for h in client.get(f"/alerts/{old}/actions").json()] == [
        ("done", "written_off", "local")]


def test_data_quality_lists_unreliable_source_data(companion):
    with companion() as s:
        item(s, "NEG", -3); item(s, "MIS", 9); batch(s, "m", "MIS", 4, 50)
        item(s, "COST", 5); batch(s, "c", "COST", 5, 50, None)
        s.add(Item(source_id="NOREC", name="No record", supplier_source_id=None, min_qty=1, sell_price=None))
        s.commit()
    q = TestClient(app).get("/inventory/quality").json()
    found = {k: [i["item_source_id"] for i in v["items"]] for k, v in q["issues"].items() if v["count"]}
    assert found == {"negative_stock": ["NEG"], "batches_do_not_match_stock": ["MIS"], "missing_cost": ["COST"],
                     "no_stock_record": ["NOREC"]}
    assert q["sales_history"]["enough"] is False


def test_backtest_against_the_naive_baseline(companion):
    with companion() as s:
        # One period tested: the last 14 days, 28 sold. 30 days before it: 30 sold, the last 14 of those with 0.
        sale(s, 1, "A", 28, 5); sale(s, 2, "A", 30, 40); sale(s, 3, "A", 0, 44)
        s.commit()
        r = backtest(s, TODAY)
    # average forecasts 30 / 30 x 14 = 14, misses by 14 of 28 = 50 %. Naive forecasts 0, misses all 28 = 100 %.
    assert (r["periods"], r["average_error_pct"], r["naive_error_pct"], r["better"]) == (1, 50.0, 100.0, "average")


def test_planning_values_are_owner_settings(companion):
    with companion() as s:
        item(s, "O", 100); sale(s, 1, "O", 30, 30)  # 1 a day
        s.commit()
    client = TestClient(app)
    assert client.get("/settings").json()["overstock_days"] == 120
    assert client.put("/settings", json={"overstock_days": 60}).json()["overstock_days"] == 60
    assert alerts(companion)["overstock:O"].payload["excess_units"] == 40
    assert client.put("/settings", json={"overstock_days": 1}).status_code == 422
