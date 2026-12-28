"""v2 Phase 4: weekly and monthly reports, estimated margin, blind count secrecy, assignment. Worked out by hand."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from app.auth import create_user
from app.config import settings
from app.main import app
from app.models import Alert, Batch, PurchaseLine, ReportRun, SaleLine, Shift, SyncRun
from app.reports.period import build_period, period_range

TODAY = date.today()
PW = "correct-horse-battery"
_n = iter(range(1, 10_000))


def sale(s, qty, price, day, batch=None):
    n = str(next(_n))
    s.add(SaleLine(source_id=n, invoice_no=n, item_source_id="A", batch_source_id=batch, quantity=qty,
                   unit_price=D(price), sold_at=datetime.combine(day, time(12))))


def synced(s, ago_minutes=0):
    at = datetime.now(timezone.utc) - timedelta(minutes=ago_minutes)
    s.add(SyncRun(kind="delta", status="ok", started_at=at, finished_at=at))


def login(name):
    c = TestClient(app)
    assert c.post("/auth/login", json={"username": name, "password": PW}).status_code == 200
    return c


def test_periods_and_what_they_are_compared_with():
    d = date
    assert period_range("week", d(2026, 3, 10)) == (d(2026, 3, 4), d(2026, 3, 10), d(2026, 2, 25), d(2026, 3, 3))
    assert period_range("month", d(2026, 5, 10)) == (d(2026, 5, 1), d(2026, 5, 10), d(2026, 4, 1), d(2026, 4, 10))
    assert period_range("month", d(2026, 1, 31)) == (d(2026, 1, 1), d(2026, 1, 31), d(2025, 12, 1), d(2025, 12, 31))
    assert period_range("month", d(2026, 3, 31))[2:] == (d(2026, 2, 1), d(2026, 2, 28))  # February is shorter


def test_week_totals_returns_and_change(companion):
    with companion() as s:
        sale(s, 10, "10.00", TODAY); sale(s, 5, "10.00", TODAY - timedelta(days=6)); sale(s, -2, "10.00", TODAY)
        sale(s, 20, "10.00", TODAY - timedelta(days=7))    # the week before
        sale(s, 1, "10.00", TODAY - timedelta(days=13))    # its first day: that week is fully covered
        synced(s); s.commit()
        r = build_period(s, "week", TODAY)
    assert (r["sales"]["gross"], r["sales"]["returns"], r["sales"]["net"]) == ("150.00", "20.00", "130.00")
    assert r["sales"]["returns_pct"] == 13.3
    assert (r["previous"]["net"], r["previous"]["change_pct"]) == ("210.00", -38.1)  # (130 - 210) / 210
    assert sum(D(x["total"]) for x in r["series"]) == D("130.00") and len(r["series"]) == 7
    assert r["incomplete"] is False and {u["kind"] for u in r["unusual"]} == {"sales_change", "returns"}


def test_unknown_comparison_and_stale_data_are_said(companion):
    with companion() as s:
        sale(s, 1, "10.00", TODAY - timedelta(days=9))  # history starts inside the earlier week
        synced(s, ago_minutes=600); s.commit()
        r = build_period(s, "week", TODAY)
    assert r["previous"]["net"] is None and r["previous"]["change_pct"] is None
    assert r["incomplete"] is True and r["unusual"] == []


def test_months_of_different_length_give_no_percentage(companion):
    with companion() as s:
        sale(s, 1, "10.00", date(2026, 2, 1)); sale(s, 5, "10.00", date(2026, 3, 31)); s.commit()
        r = build_period(s, "month", date(2026, 3, 31))
    assert (r["previous"]["net"], r["previous"]["change_pct"]) == ("10.00", None)


def test_margin_only_when_nearly_all_costs_are_known(companion):
    with companion() as s:
        for sid, cost in (("b1", "6.00"), ("b0", "0.00")):
            s.add(Batch(source_id=sid, item_source_id="A", expiry_date=TODAY, quantity=0, unit_cost=D(cost)))
        sale(s, 10, "10.00", TODAY, "b1"); sale(s, -1, "10.00", TODAY, "b1"); s.commit()
        m = build_period(s, "week", TODAY)["margin"]
        assert (m["amount"], m["pct"], m["sales_with_cost_pct"]) == ("36.00", 40.0, 100.0)  # 9 x (10 - 6)
        sale(s, 4, "10.00", TODAY, "b0"); s.commit()     # a cost of 0 is unknown, not free
        m = build_period(s, "week", TODAY)["margin"]
    assert m["amount"] is None and m["pct"] is None and m["sales_with_cost_pct"] == 73.3  # 110 of 150


def test_cash_purchases_target_and_separate_balances(companion):
    with companion() as s:
        noon = datetime.combine(TODAY, time(12))
        for diff in ("-15.00", "4.00", "-1.50"):
            s.add(Shift(status="closed", opened_at=noon, closed_at=noon, opening_float=0, difference=D(diff)))
        s.add(PurchaseLine(source_id="p", purchase_no="p", item_source_id="A", quantity=3, unit_cost=D("7.00"), purchased_at=noon))
        sale(s, 7, "10.00", TODAY); s.commit()
    c = TestClient(app)
    c.put("/settings", json={"daily_target": "20"})
    customer = c.post("/credit/customers", json={"name": "Fake"}).json()["id"]
    c.post(f"/credit/customers/{customer}/entries", json={"kind": "charge", "amount": "50"})
    r = c.get("/reports/period?period=week").json()
    assert (r["cash"]["short"], r["cash"]["over"], r["cash"]["shifts_with_late_data"]) == ("16.50", "4.00", 3)
    assert r["purchases"] == "21.00" and r["target"] == {"amount": "140.00", "pct": 50.0}
    assert r["balances"]["source"] == "companion" and r["balances"]["customers_owe"] == "50.00"
    assert r["sales"]["net"] == "70.00"  # credit never mixes with sales
    assert c.get("/reports/period.pdf?period=month").content.startswith(b"%PDF")
    with companion() as s:
        assert (s.query(ReportRun).one().kind, s.query(ReportRun).one().status) == ("month", "ok")
    c.put("/features", json={"credit": False, "closing": False})
    r = c.get("/reports/period?period=week").json()
    assert r["cash"] is None and r["balances"]["customers_owe"] is None


@pytest.fixture
def staff(companion, monkeypatch):
    monkeypatch.setattr(settings, "auth_required", True)
    for name, role in (("cash1", "cashier"), ("pharma1", "pharmacist"), ("owner1", "owner")):
        create_user(name, PW, role)
    return companion


def test_cashier_cannot_work_out_the_expected_cash_while_the_shift_is_open(staff):
    with staff() as s:
        sale(s, 1, "777.00", TODAY); s.commit()
    cashier, pharmacist = login("cash1"), login("pharma1")
    assert cashier.get("/sales/overview").json()["today"]["total"] == "777.00"
    shift = cashier.post("/shifts/open", json={"opening_float": "100"}).json()["id"]
    for path in ("/sales/overview", "/assistant/ask?q=sales_today", "/shifts/current"):
        r = cashier.get(path)
        assert r.status_code == 200 and "777" not in r.text, path
    assert cashier.get("/reports/period?period=week").status_code == 403
    assert pharmacist.get("/sales/overview").json()["today"]["total"] == "777.00"
    assert cashier.post(f"/shifts/{shift}/close", json={"counted_cash": "100"}).status_code == 200
    assert cashier.get("/sales/overview").json()["today"]["total"] == "777.00"


def test_alerts_are_assigned_only_to_people_who_can_act(staff):
    with staff() as s:
        now = datetime.now(timezone.utc)
        s.add(Alert(key="k", kind="expiry", item_source_id="A", payload={}, status="open", first_seen=now, last_seen=now))
        s.commit(); aid = s.query(Alert).one().id
    c = login("pharma1")
    assert [u["username"] for u in c.get("/alerts/assignees").json()] == ["owner1", "pharma1"]
    assert c.post(f"/alerts/{aid}/actions", json={"action": "assigned", "assignee": "cash1"}).status_code == 422
    assert c.post(f"/alerts/{aid}/actions", json={"action": "assigned", "assignee": "owner1"}).status_code == 200
    assert c.get("/alerts").json()[0]["assignee"] == "owner1"
