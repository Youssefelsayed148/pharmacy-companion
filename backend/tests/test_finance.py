"""Phase 4 money logic, checked against numbers worked out by hand (no mocks)."""
from datetime import date, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from app.finance.money import cash_difference, credit_ageing, expected_cash, supplier_dues
from app.main import app
from app.models import PurchaseLine, SaleLine

TODAY = date.today()


def D(s):
    return Decimal(s)


def test_cash_difference_by_hand():
    # float 100.00 + sales 250.50 - card 80.00 = 270.50 expected; 268.00 counted = 2.50 short
    exp = expected_cash(D("100"), D("250.50"), D("80"))
    assert exp == D("270.50")
    assert cash_difference(D("268"), exp) == D("-2.50")
    assert cash_difference(D("271"), exp) == D("0.50")


def test_shift_is_blind_and_counts_only_sales_in_its_window(companion):
    sf, c = companion, TestClient(app)
    with sf() as s:  # a sale BEFORE the shift opens must not count
        s.add(SaleLine(source_id="old", invoice_no="o", item_source_id="A", quantity=9, unit_price=D("100"),
                       sold_at=datetime.now() - timedelta(hours=2)))
        s.commit()
    shift = c.post("/shifts/open", json={"opening_float": "100.00"}).json()
    assert c.post("/shifts/open", json={}).status_code == 409  # only one open shift
    with sf() as s:  # 3 x 10.00 + 2 x 5.50 = 41.00 during the shift
        for n, (q, p) in enumerate([(3, "10.00"), (2, "5.50")]):
            s.add(SaleLine(source_id=f"n{n}", invoice_no="x", item_source_id="A", quantity=q, unit_price=D(p),
                           sold_at=datetime.now()))
        s.commit()
    cur = c.get("/shifts/current").json()["shift"]
    assert not {"expected_cash", "sales_total", "difference"} & set(cur)  # blind while open
    closed = c.post(f"/shifts/{shift['id']}/close", json={"counted_cash": "130.00", "non_cash_total": "10.00"}).json()
    # expected = 100 + 41.00 - 10.00 = 131.00; counted 130.00 -> -1.00
    assert closed["sales_total"] == "41.00" and closed["expected_cash"] == "131.00"
    assert closed["difference"] == "-1.00"
    assert c.post(f"/shifts/{shift['id']}/close", json={"counted_cash": "1"}).status_code == 409
    assert c.get("/shifts").json()[0]["difference"] == "-1.00"


def test_credit_ageing_pays_oldest_first():
    entries = [("charge", D("100"), TODAY - timedelta(days=100)), ("charge", D("50"), TODAY - timedelta(days=40)),
               ("charge", D("30"), TODAY - timedelta(days=5)), ("payment", D("120"), TODAY)]
    a = credit_ageing(entries, TODAY)
    # the 100 is paid, 20 of the 50 is paid -> 30 left at 40 days, 30 at 5 days; balance 180 - 120 = 60
    assert a.balance == D("60.00")
    assert a.buckets == {"0_30": D("30.00"), "31_60": D("30.00"), "61_90": D("0.00"), "91_plus": D("0.00")}
    assert a.oldest_open_charge == TODAY - timedelta(days=40)
    over = credit_ageing([("charge", D("10"), TODAY), ("payment", D("25"), TODAY)], TODAY)
    assert over.balance == D("-15.00") and sum(over.buckets.values()) == 0


def test_credit_api_void_restores_balance(companion):
    c = TestClient(app)
    cid = c.post("/credit/customers", json={"name": "Test customer"}).json()["id"]
    c.post(f"/credit/customers/{cid}/entries", json={"kind": "charge", "amount": "100"})
    pay = c.post(f"/credit/customers/{cid}/entries", json={"kind": "payment", "amount": "40"}).json()["id"]
    assert c.get("/credit/customers").json()["total_owed"] == "60.00"
    c.post(f"/credit/entries/{pay}/void")
    assert c.get("/credit/customers").json()["total_owed"] == "100.00"
    assert c.post(f"/credit/customers/{cid}/entries", json={"kind": "charge", "amount": "-5"}).status_code == 422


def test_supplier_dues_by_hand():
    inv = [(D("100"), TODAY - timedelta(days=10), TODAY - timedelta(days=40)),
           (D("200"), TODAY + timedelta(days=5), TODAY - timedelta(days=10)),
           (D("50"), None, TODAY - timedelta(days=3))]
    d = supplier_dues(inv, [D("120")], TODAY)  # 100 + 20 -> 180 + 50 left, nothing overdue
    assert (d.due, d.overdue, d.credit_left) == (D("230.00"), D("0.00"), D("0.00"))
    d = supplier_dues(inv, [D("60")], TODAY)  # 40 of the overdue invoice left
    assert (d.due, d.overdue) == (D("290.00"), D("40.00"))
    assert d.next_due == TODAY - timedelta(days=10)
    d = supplier_dues(inv, [D("400")], TODAY)  # paid 350 of 350, 50 ahead
    assert (d.due, d.credit_left) == (D("0.00"), D("50.00"))


def test_dues_from_synced_purchase_only_once(companion):
    sf, c = companion, TestClient(app)
    with sf() as s:  # 10 x 2.50 + 4 x 5.00 = 45.00
        for n, (q, cost) in enumerate([(10, "2.50"), (4, "5.00")]):
            s.add(PurchaseLine(source_id=f"p{n}", purchase_no="P1", item_source_id="A", supplier_source_id="S1",
                               quantity=q, unit_cost=D(cost), purchased_at=datetime.now()))
        s.commit()
    avail = c.get("/dues/purchases").json()
    assert [(p["purchase_no"], p["total"]) for p in avail] == [("P1", "45.00")]
    body = {"supplier_source_id": "S1", "amount": "45.00", "purchase_no": "P1",
            "due_date": (TODAY - timedelta(days=1)).isoformat()}
    assert c.post("/dues/invoices", json=body).status_code == 201
    assert c.post("/dues/invoices", json=body).status_code == 409
    assert c.get("/dues/purchases").json() == []
    sup = c.get("/dues/suppliers").json()
    assert (sup["total_due"], sup["total_overdue"]) == ("45.00", "45.00")
    c.post("/dues/payments", json={"supplier_source_id": "S1", "amount": "15"})
    assert c.get("/dues/suppliers").json()["total_overdue"] == "30.00"


def test_invoice_due_today_is_not_overdue_yet():
    d = supplier_dues([(D("80"), TODAY, TODAY - timedelta(days=30))], [], TODAY)
    assert (d.due, d.overdue) == (D("80.00"), D("0.00"))
    d = supplier_dues([(D("80"), TODAY - timedelta(days=1), TODAY - timedelta(days=30))], [], TODAY)
    assert d.overdue == D("80.00")


def test_same_purchase_number_from_two_suppliers_can_both_be_billed(companion):
    sf, c = companion, TestClient(app)
    with sf() as s:
        for n, sup in enumerate(["S1", "S2"]):
            s.add(PurchaseLine(source_id=f"q{n}", purchase_no="P9", item_source_id="A", supplier_source_id=sup,
                               quantity=1, unit_cost=D("10"), purchased_at=datetime.now()))
        s.commit()
    assert len(c.get("/dues/purchases").json()) == 2
    assert c.post("/dues/invoices", json={"supplier_source_id": "S1", "amount": "10", "purchase_no": "P9"}).status_code == 201
    left = c.get("/dues/purchases").json()
    assert [(p["supplier_source_id"], p["purchase_no"]) for p in left] == [("S2", "P9")]
    assert c.post("/dues/invoices", json={"supplier_source_id": "S2", "amount": "10", "purchase_no": "P9"}).status_code == 201
    assert c.post("/dues/invoices", json={"supplier_source_id": "S2", "amount": "10", "purchase_no": "P9"}).status_code == 409
