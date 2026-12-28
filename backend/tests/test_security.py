"""Phase 6: login, roles, activity log, backups and Excel export. Real database and real pg_dump/pg_restore."""
import io
import os
import stat
from datetime import date, datetime
from decimal import Decimal

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict
from sqlalchemy import select

from app import backup
from app.auth import create_user, hash_password, verify_password
from app.config import settings
from app.main import app
from app.models import ActivityLog, AppSession, BackupRun, Customer, Item, PurchaseLine, Supplier

PW = "correct-horse-battery"


@pytest.fixture
def auth_on(companion, monkeypatch):
    monkeypatch.setattr(settings, "auth_required", True)
    return companion


def client_for(username: str) -> TestClient:
    c = TestClient(app)
    r = c.post("/auth/login", json={"username": username, "password": PW})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture
def users(auth_on):
    for name, role in (("owner1", "owner"), ("pharma1", "pharmacist"), ("cash1", "cashier")):
        create_user(name, PW, role)
    return {n: client_for(n) for n in ("owner1", "pharma1", "cash1")}


def test_password_is_hashed_and_checked():
    h = hash_password(PW)
    assert h != PW and PW not in h and verify_password(h, PW) and not verify_password(h, PW + "x")


def test_login_required_and_wrong_password_rejected(auth_on):
    create_user("owner1", PW, "owner")
    c = TestClient(app)
    assert c.get("/health").status_code == 200
    assert c.get("/alerts/summary").status_code == 401
    assert c.post("/auth/login", json={"username": "owner1", "password": "nope"}).status_code == 401
    assert c.post("/auth/login", json={"username": "ghost", "password": PW}).status_code == 401
    assert c.post("/auth/login", json={"username": "owner1", "password": PW}).status_code == 200
    assert c.get("/auth/me").json()["role"] == "owner" and c.get("/alerts/summary").status_code == 200


def test_session_token_is_stored_only_as_a_hash_and_logout_ends_it(users, companion):
    c = users["cash1"]
    token = c.cookies.get("pc_session")
    with companion() as s:
        assert token not in [x.token_hash for x in s.scalars(select(AppSession))]
    assert c.get("/auth/me").status_code == 200
    c.post("/auth/logout")
    replay = TestClient(app)
    replay.cookies.set("pc_session", token)
    assert replay.get("/auth/me").status_code == 401


def test_role_matrix(users):
    cash, pharma, owner = users["cash1"], users["pharma1"], users["owner1"]
    # cashier: shifts and read-only stock views, nothing with money records
    assert cash.get("/stock").status_code == 200
    assert cash.get("/notifications/status").status_code == 200
    assert cash.post("/shifts/open", json={}).status_code == 201
    for path in ("/credit/customers", "/dues/suppliers", "/orders/suggestions", "/reports/daily", "/shifts", "/users", "/activity"):
        assert cash.get(path).status_code == 403, path
    assert cash.put("/settings", json={"currency": "X"}).status_code == 403
    # pharmacist: credit, dues, orders, reports; no voids, settings, users, Telegram
    cid = pharma.post("/credit/customers", json={"name": "Test customer"}).json()["id"]
    eid = pharma.post(f"/credit/customers/{cid}/entries", json={"kind": "charge", "amount": "10"}).json()["id"]
    assert pharma.get("/orders/suggestions").status_code == 200 and pharma.get("/backups/status").status_code == 200
    assert pharma.post(f"/credit/entries/{eid}/void").status_code == 403
    for path in ("/users", "/activity", "/backups", "/notifications/log"):
        assert pharma.get(path).status_code == 403, path
    assert pharma.put("/settings", json={"currency": "X"}).status_code == 403
    assert pharma.post("/notifications/telegram/daily").status_code == 403
    # owner: everything above
    assert owner.post(f"/credit/entries/{eid}/void").status_code == 200
    assert owner.put("/settings", json={"currency": "X"}).status_code == 200
    assert owner.get("/users").status_code == 200 and owner.get("/activity").status_code == 200


def test_actor_comes_from_the_login_not_the_request(users):
    pharma = users["pharma1"]
    cid = pharma.post("/credit/customers", json={"name": "Test customer"}).json()["id"]
    pharma.post(f"/credit/customers/{cid}/entries", json={"kind": "charge", "amount": "10", "actor": "the-boss"})
    assert pharma.get(f"/credit/customers/{cid}").json()["entries"][0]["actor"] == "pharma1"


def test_activity_log_records_who_did_what(users, companion):
    pharma, owner = users["pharma1"], users["owner1"]
    cid = pharma.post("/credit/customers", json={"name": "Test customer"}).json()["id"]
    eid = pharma.post(f"/credit/customers/{cid}/entries", json={"kind": "payment", "amount": "5"}).json()["id"]
    owner.post(f"/credit/entries/{eid}/void")
    TestClient(app).post("/auth/login", json={"username": "owner1", "password": "bad"})
    rows = {(r["action"], r["username"], r["role"]) for r in owner.get("/activity").json()}
    assert {("credit_entry", "pharma1", "pharmacist"), ("credit_entry_voided", "owner1", "owner"),
            ("login", "owner1", "owner"), ("login_failed", "owner1", None)} <= rows
    assert PW not in str(owner.get("/activity").json())


def test_last_owner_cannot_be_demoted_or_disabled(users):
    owner = users["owner1"]
    me = next(u for u in owner.get("/users").json() if u["username"] == "owner1")
    assert owner.patch(f"/users/{me['id']}", json={"role": "pharmacist"}).status_code == 409
    assert owner.patch(f"/users/{me['id']}", json={"active": False}).status_code == 409
    owner.post("/users", json={"username": "owner2", "password": PW, "role": "owner"})
    assert owner.patch(f"/users/{me['id']}", json={"role": "pharmacist"}).status_code == 200


def test_disabled_user_loses_access_and_weak_password_is_refused(users):
    owner, cash = users["owner1"], users["cash1"]
    uid = next(u["id"] for u in owner.get("/users").json() if u["username"] == "cash1")
    assert owner.post("/users", json={"username": "x1", "password": "short", "role": "cashier"}).status_code == 422
    owner.patch(f"/users/{uid}", json={"active": False})
    assert cash.get("/auth/me").status_code == 401
    assert TestClient(app).post("/auth/login", json={"username": "cash1", "password": PW}).status_code == 401


def test_lockout_after_five_failures_and_a_good_login_resets_the_count(auth_on):
    create_user("owner1", PW, "owner")
    create_user("owner2", PW, "owner")
    c = TestClient(app)
    bad = {"username": "owner1", "password": "nope"}
    for _ in range(4):
        assert c.post("/auth/login", json=bad).status_code == 401
    assert c.post("/auth/login", json={"username": "owner1", "password": PW}).status_code == 200  # resets
    for _ in range(5):
        assert c.post("/auth/login", json=bad).status_code == 401
    assert c.post("/auth/login", json={"username": "owner1", "password": PW}).status_code == 429  # locked, even with the right password
    assert c.post("/auth/login", json={"username": "owner2", "password": PW}).status_code == 200  # others unaffected


def test_password_change_ends_other_sessions(users):
    a = users["cash1"]
    b = client_for("cash1")
    assert a.post("/auth/password", json={"current_password": PW, "new_password": "short"}).status_code == 422
    assert a.post("/auth/password", json={"current_password": "wrong-one-here", "new_password": PW + "2"}).status_code == 403
    assert a.post("/auth/password", json={"current_password": PW, "new_password": PW + "2"}).status_code == 200
    assert a.get("/auth/me").status_code == 200 and b.get("/auth/me").status_code == 401


# ---- Excel ----

def test_order_export_as_excel_has_real_numbers(companion):
    from openpyxl import load_workbook
    c = TestClient(app)
    with companion() as s:
        s.add(Supplier(source_id="7", name="S"))
        for sid, name, cost in (("1", "Item one", "6.50"), ("2", "Item two", "0.75")):
            s.add(Item(source_id=sid, name=name))
            s.add(PurchaseLine(source_id=sid, purchase_no=sid, item_source_id=sid, quantity=1, unit_cost=Decimal(cost),
                               purchased_at=datetime(2026, 1, 1)))
        s.commit()
    body = {"request_id": "request-1", "supplier_source_id": "7", "lines": [
        {"item_source_id": "1", "item_name": "Item one", "qty": 30, "est_unit_cost": "6.50"},
        {"item_source_id": "2", "item_name": "Item two", "qty": 5, "est_unit_cost": "0.75"}]}
    r = c.post("/orders/approve?format=xlsx", json=body)
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    ws = load_workbook(io.BytesIO(r.content)).active
    rows = list(ws.values)
    assert rows[0] == ("supplier", "item", "qty", "est_unit_cost", "est_line_total")
    assert [(x[1], x[2], Decimal(str(x[3])), Decimal(str(x[4]))) for x in rows[1:3]] == [
        ("Item one", 30, Decimal("6.5"), Decimal("195")), ("Item two", 5, Decimal("0.75"), Decimal("3.75"))]
    assert rows[3][1] == "Total" and Decimal(str(rows[3][4])) == Decimal("198.75")  # 195.00 + 3.75
    assert c.post("/orders/approve?format=pdf", json=body).status_code == 422
    assert c.get("/orders/export.xlsx").status_code == 200


# ---- backups ----

def _admin_conn():
    d = conninfo_to_dict(os.environ["TEST_LEGACY_ADMIN_URL"])
    d["dbname"] = "postgres"
    return psycopg.connect(**d, autocommit=True)


def test_backup_restores_into_a_clean_database_and_is_private(companion, tmp_path):
    with companion() as s:
        s.add(Customer(name="Restore check"))
        s.commit()
    out = backup.run_backup(os.environ["TEST_DATABASE_URL"], str(tmp_path), keep=5)
    dump = tmp_path / out["file_name"]
    assert dump.stat().st_size > 0 and stat.S_IMODE(dump.stat().st_mode) == 0o600
    with _admin_conn() as c:
        c.execute("drop database if exists companion_restore_check")
        c.execute("create database companion_restore_check")
    target = os.environ["TEST_DATABASE_URL"].replace("/companion_test", "/companion_restore_check")
    try:
        backup.restore(str(dump), target)
        with psycopg.connect(target.replace("+psycopg", "")) as c:
            assert c.execute("select name from customer").fetchall() == [("Restore check",)]
        with pytest.raises(RuntimeError, match="not empty"):
            backup.restore(str(dump), target)  # a second restore into a filled database is refused
    finally:
        with _admin_conn() as c:
            c.execute("drop database if exists companion_restore_check")
    with pytest.raises(RuntimeError, match="live database"):
        backup.restore(str(dump), os.environ["TEST_DATABASE_URL"])
    assert backup.status()["state"] == "ok"


def test_backup_keeps_only_the_newest_copies(companion, tmp_path):
    for _ in range(4):
        backup.run_backup(os.environ["TEST_DATABASE_URL"], str(tmp_path), keep=2)
    assert len(list(tmp_path.glob("companion-*.dump"))) == 2


def test_failed_backup_is_logged_and_visible(companion, tmp_path):
    bad = os.environ["TEST_DATABASE_URL"].replace("/companion_test", "/does_not_exist")
    with pytest.raises(RuntimeError):
        backup.run_backup(bad, str(tmp_path))
    assert list(tmp_path.glob("*.dump")) == []
    st = backup.status()
    assert st["state"] == "failing" and "does_not_exist" in st["last_error"]
    with companion() as s:
        assert s.scalars(select(BackupRun)).one().status == "failed"


def test_unusable_backup_folder_is_recorded_as_failed_not_left_running(companion, tmp_path):
    blocker = tmp_path / "a-regular-file"
    blocker.write_text("x")
    with pytest.raises(Exception):
        backup.run_backup(os.environ["TEST_DATABASE_URL"], str(blocker / "backups"))
    with companion() as s:
        assert s.scalars(select(BackupRun)).one().status == "failed"
    assert backup.status()["state"] == "failing"
