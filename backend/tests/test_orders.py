"""v2 Phase 3: ordering limits, orders on their way, receipts, budget, price comparison. Worked out by hand."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.main import app
from app.models import Alert, Item, OrderDraft, PurchaseLine, SaleLine, StockLevel, Supplier
from app.rules.common import order_quantity
from app.rules.engine import run_rules

TODAY = date.today()
ORDER = ["shortage", "stockout_risk"]
_n = iter(range(1, 10_000))


def buy(s, item, qty, cost, on=TODAY, supplier="7"):
    n = str(next(_n))
    s.add(PurchaseLine(source_id=f"p{n}", purchase_no=n, item_source_id=item, supplier_source_id=supplier, quantity=qty,
                       unit_cost=D(cost), purchased_at=datetime.combine(on, time(9))))


@pytest.fixture
def shop(companion):
    """Item A: 2 a day, 4 in stock, minimum 10. Needs 2 x (3 + 14) - 4 = 30. Last cost 5.00."""
    with companion() as s:
        s.add_all([Supplier(source_id="7", name="Seven"), Supplier(source_id="8", name="Eight"),
                   Item(source_id="A", name="Item A", supplier_source_id="7", min_qty=10),
                   StockLevel(source_id="A", item_source_id="A", quantity=4),
                   SaleLine(source_id="s1", invoice_no="1", item_source_id="A", quantity=60, unit_price=D("9"),
                            sold_at=datetime.combine(TODAY - timedelta(days=30), time(12)))])
        buy(s, "A", 50, "5.00", TODAY - timedelta(days=40))
        s.commit()
    run_rules(companion, TODAY, ORDER)
    return companion


def line(client):
    return client.get("/orders/suggestions").json()[0]["lines"][0]


def order(client, qty=30, request="request-1", on_order=0, cost="5.00", **kw):
    return client.post("/orders/approve", json={"request_id": request, "supplier_source_id": "7", "lines": [
        {"item_source_id": "A", "qty": qty, "est_unit_cost": cost, "on_order_qty": on_order}], **kw})


def test_order_quantity_limits():
    assert order_quantity(30, None, None) == 30
    assert order_quantity(30, 12, None) == 36      # whole packs
    assert order_quantity(5, None, 20) == 20       # smallest order
    assert order_quantity(5, 12, 20) == 24         # both: 20 rounded up to 2 packs
    assert order_quantity(0, 12, 20) == 0          # nothing needed, nothing ordered


def test_item_and_supplier_rules_change_the_suggestion(shop):
    client = TestClient(app)
    assert (line(client)["suggested_qty"], line(client)["est_line_total"]) == (30, "150.00")
    client.put("/items/A/rule", json={"pack_size": 12})
    assert (line(client)["needed_qty"], line(client)["suggested_qty"], line(client)["est_line_total"]) == (30, 36, "180.00")
    assert client.put("/orders/suppliers/7/rule", json={"lead_time_days": 8, "min_order_value": "500"}).status_code == 200
    assert (line(client)["needed_qty"], line(client)["suggested_qty"]) == (40, 48)  # 2 x (8 + 14) - 4
    assert client.get("/orders/suggestions").json()[0]["rule"] == {"lead_time_days": 8, "min_order_value": "500.00"}
    assert client.put("/orders/suppliers/99/rule", json={}).status_code == 404


def test_repeated_approval_makes_one_order_and_nothing_is_suggested_twice(shop):
    client = TestClient(app)
    first, again = order(client), order(client)
    assert first.status_code == again.status_code == 200 and first.text == again.text
    assert first.headers["X-Order-Draft-Id"] == again.headers["X-Order-Draft-Id"]
    with shop() as s:
        assert s.scalar(select(func.count()).select_from(OrderDraft)) == 1
    assert order(client, qty=31).status_code == 409                       # same request, other content
    assert order(client, request="request-2").status_code == 409          # a second person with an old screen
    assert (line(client)["on_order_qty"], line(client)["suggested_qty"]) == (30, 0)
    assert "Item A" not in client.get("/orders/export.csv").text


def test_two_people_approving_at_the_same_moment_make_one_order(shop):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as pool:
        codes = list(pool.map(lambda n: order(TestClient(app), request=f"request-{n}").status_code, range(4)))
    assert sorted(codes) == [200, 409, 409, 409]


def test_stale_cost_and_unknown_items_are_refused(shop):
    client = TestClient(app)
    assert order(client, cost="4.00").status_code == 409
    assert order(client, cost=None).status_code == 409
    assert client.post("/orders/approve", json={"request_id": "request-9", "lines": [
        {"item_source_id": "ghost", "qty": 1}]}).status_code == 422
    assert client.post("/orders/approve", json={"lines": [{"item_source_id": "A", "qty": 1}]}).status_code == 422
    with shop() as s:
        assert s.scalar(select(func.count()).select_from(OrderDraft)) == 0


def test_receipts_are_matched_oldest_order_first_and_only_once(shop):
    client = TestClient(app)
    order(client, qty=20)
    order(client, qty=10, request="request-2", on_order=20)
    with shop() as s:
        buy(s, "A", 25, "5.50")                                    # fills the first order, 5 of the second
        buy(s, "A", 99, "1.00", TODAY - timedelta(days=5))          # dated before the approval: not a receipt
        buy(s, "A", 99, "1.00", supplier="8")                       # from another supplier: not this order
        s.commit()
    second, first = client.get("/orders").json()
    assert (first["state"], first["lines"][0]["received_qty"], first["lines"][0]["received_unit_cost"]) == ("received", 20, "5.50")
    assert (second["state"], second["lines"][0]["received_qty"]) == ("partly_received", 5)
    assert first["lines"][0]["suggested_qty"] == 30 and first["events"][0]["detail"] == {"changed_lines": 1}
    run_rules(shop, TODAY, ORDER)
    assert line(client)["on_order_qty"] == 5
    assert client.post(f"/orders/{second['id']}/cancel").status_code == 409  # part of it arrived
    assert client.post(f"/orders/{second['id']}/close").status_code == 200
    assert line(client)["on_order_qty"] == 0


def test_cancel_and_late_orders_free_the_suggestion(shop):
    client = TestClient(app)
    oid = order(client).headers["X-Order-Draft-Id"]
    assert client.post(f"/orders/{oid}/cancel").json() == client.post(f"/orders/{oid}/cancel").json()
    assert line(client)["suggested_qty"] == 30
    assert [e["event"] for e in client.get("/orders").json()[0]["events"]] == ["approved", "exported", "cancelled"]
    assert client.post(f"/orders/{oid}/close").status_code == 409
    oid = int(order(client, request="request-2").headers["X-Order-Draft-Id"])
    with shop() as s:
        s.get(OrderDraft, oid).approved_at -= timedelta(days=31)  # the limit is 30 days (placeholder)
        s.commit()
    run_rules(shop, TODAY, ORDER)
    assert client.get("/orders").json()[0]["state"] == "late" and line(client)["suggested_qty"] == 30


def test_budget_counts_purchases_and_orders_on_their_way(shop):
    client = TestClient(app)
    assert client.get("/orders/budget").json()["left"] is None and "over_budget" not in line(client)
    with shop() as s:
        buy(s, "A", 10, "5.00")  # 50.00 this month
        s.commit()
    client.put("/settings", json={"monthly_purchase_budget": "190"})
    b = client.get("/orders/budget").json()
    assert (b["bought"], b["on_order"], b["left"]) == ("50.00", "0.00", "140.00")
    assert line(client)["over_budget"] is True  # needs 150.00
    order(client, qty=20)
    b = client.get("/orders/budget").json()
    assert (b["on_order"], b["left"]) == ("100.00", "40.00")
    assert (line(client)["suggested_qty"], line(client)["over_budget"]) == (10, True)  # 50.00 of the 40.00 left
    client.put("/settings", json={"monthly_purchase_budget": "200"})
    assert line(client)["over_budget"] is False  # exactly the 50.00 left


def test_price_comparison_is_off_until_switched_on(shop):
    client = TestClient(app)
    with shop() as s:
        buy(s, "A", 1, "4.20", TODAY - timedelta(days=20), supplier="8")
        buy(s, "A", 1, "9.99", TODAY - timedelta(days=400), supplier="8")  # too old
        s.commit()
    assert line(client)["other_prices"] == []
    assert client.put("/features", json={"price_comparison": True}).status_code == 200
    assert [(p["supplier_name"], p["unit_cost"]) for p in line(client)["other_prices"]] == [("Eight", "4.20"), ("Seven", "5.00")]


def test_running_out_items_are_suggested_too(shop):
    with shop() as s:
        s.scalar(select(StockLevel)).quantity = 10  # minimum 10, 5 days at 2 a day
        s.commit()
    client = TestClient(app)
    client.put("/orders/suppliers/7/rule", json={"lead_time_days": 6})
    assert (line(client)["reason"], line(client)["suggested_qty"]) == ("stockout_risk", 30)  # 2 x 20 - 10
    with shop() as s:
        assert [a.kind for a in s.scalars(select(Alert).where(Alert.status == "open"))] == ["stockout_risk"]
