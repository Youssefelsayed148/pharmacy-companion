"""v2 Phase 7: update tools, status, log retention, access revocation, plans and working without the source.
Real PostgreSQL, real pg_dump/pg_restore, the real app. No mocks."""
import asyncio
import os
import socket
from datetime import date, datetime, timedelta, timezone

import psycopg
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from starlette.requests import Request

from app import appsettings, backup, features, monitoring, retention
from app.api import events as events_api
from app.auth import CurrentUser, create_user, recheck
from app.automation import outbox, templates
from app.config import Settings, settings
from app.events import bus
from app.main import app
from app.models import (ActivityLog, Alert, AppSession, AssistantDraft, AssistantRun, BackupRun, CreditEntry, Customer, Item,
                        NotificationLog, OrderDraft, OutboundMessage, ReportRun, SaleLine, Shift, SyncRun, Task)
from app.sync import service
from app.version import VERSION
from test_automation import late_order, switch
from test_security import PW, auth_on, client_for, users  # noqa: F401  (shared helpers and fixtures)

DB = os.environ.get("TEST_DATABASE_URL", "")


def _ago(**kw) -> datetime:
    return datetime.now(timezone.utc) - timedelta(**kw)


def _add(sf, *rows) -> None:
    with sf() as s:
        s.add_all(rows)
        s.commit()


def _run(kind: str, status: str, **ago) -> SyncRun:
    return SyncRun(kind=kind, status=status, started_at=_ago(**ago), finished_at=None if status == "running" else _ago(**ago),
                   error="Boom: no route" if status == "failed" else None)


def _parts() -> dict[str, dict]:
    return {p["name"]: p for p in monitoring.status()["parts"]}


# ---- 1. updates: the database side of scripts/update.* ----

def _databases() -> set[str]:
    with psycopg.connect(DB.replace("+psycopg", "").replace("/companion_test", "/postgres")) as c:
        return {r[0] for r in c.execute("select datname from pg_database")}


def test_version_has_one_source(companion):
    c = TestClient(app)
    assert c.get("/health").json() == {"status": "ok", "version": VERSION}
    assert c.get("/system/status").json()["version"] == VERSION


def test_verify_restores_the_dump_and_rejects_a_damaged_or_empty_one(companion, tmp_path):
    _add(companion, Customer(name="Test customer"))
    out = backup.run_backup(DB, str(tmp_path), recipient="", copy_dir="")
    dump = tmp_path / out["file_name"]
    before = _databases()
    ok = backup.verify(str(dump), DB)
    assert ok["revision"] and ok["tables"] > 20 and ok["rows"] >= 1

    _add(companion, Shift(status="open", opened_at=datetime.now(), opened_by="x", opening_float=0))  # a table the dump has empty
    with pytest.raises(RuntimeError, match="shift"):
        backup.verify(str(dump), DB)

    broken = tmp_path / "companion-broken.dump"
    broken.write_bytes(dump.read_bytes()[: dump.stat().st_size // 2])
    with pytest.raises(RuntimeError):
        backup.verify(str(broken), DB)
    assert _databases() == before  # the throwaway databases are gone, also after a failure


def test_going_back_keeps_the_replaced_database(tmp_path):
    """Works on its own databases: rename needs that nobody is connected."""
    live = DB.replace("+psycopg", "").replace("/companion_test", "/p7_live")
    admin = DB.replace("+psycopg", "").replace("/companion_test", "/postgres")

    def names(url: str) -> list[str]:
        with psycopg.connect(url) as c:
            return [r[0] for r in c.execute("select name from note order by name")]

    def drop_all():
        with psycopg.connect(admin, autocommit=True) as c:
            for name in ("p7_live", "p7_restored", "p7_kept"):
                c.execute(f"drop database if exists {name}")

    drop_all()
    try:
        with psycopg.connect(admin, autocommit=True) as c:
            c.execute("create database p7_live")
        with psycopg.connect(live) as c:
            c.execute("create table note (name text)")
            c.execute("insert into note values ('before')")
        dump = tmp_path / "companion-x.dump"
        args, env = backup._conn(live)
        backup._dump(dump, args[:-1], env, args[-1], "")
        with psycopg.connect(live) as c:
            c.execute("insert into note values ('later')")

        backup.restore_new(str(dump), "p7_restored", live)
        with pytest.raises(psycopg.errors.DuplicateDatabase):
            backup.restore_new(str(dump), "p7_restored", live)  # never into a database that exists
        with pytest.raises(RuntimeError, match="name"):
            backup.restore_new(str(dump), 'x"; drop database p7_live', live)
        with pytest.raises(psycopg.errors.InvalidCatalogName):
            backup.swap("p7_missing", "p7_kept", live)
        assert names(live) == ["before", "later"]  # a failed swap leaves the live database in place

        backup.swap("p7_restored", "p7_kept", live)
        assert names(live) == ["before"]
        assert names(live.replace("p7_live", "p7_kept")) == ["before", "later"]
    finally:
        drop_all()


# ---- 2. status ----

def test_status_shows_each_failure_and_how_it_recovers(companion, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "sync_enabled", True)
    monkeypatch.setattr(settings, "backups_dir", str(tmp_path))
    assert {n: _parts()[n]["code"] for n in ("source", "reconciliation", "jobs", "backups", "reports")} == dict.fromkeys(
        ("source", "reconciliation", "jobs", "backups", "reports"), "never")

    _add(companion, _run("delta", "ok", seconds=5), _run("reconcile", "ok", hours=2), _run("rules", "ok", minutes=5),
         BackupRun(started_at=_ago(hours=2), finished_at=_ago(hours=2), status="ok", size_bytes=1000),
         ReportRun(report_date=datetime.now().date(), status="ok", started_at=_ago(hours=2), finished_at=_ago(hours=2)))
    parts = _parts()
    for name in ("source", "reconciliation", "jobs", "backups", "reports"):
        assert parts[name]["state"] == "ok", parts[name]
    assert parts["notifications"] == {**parts["notifications"], "state": "off", "code": "module_off"}

    _add(companion, _run("delta", "failed", seconds=1), _run("reconcile", "failed", hours=1), _run("retention", "failed", hours=1),
         BackupRun(started_at=_ago(hours=1), finished_at=_ago(hours=1), status="failed", error="disk full"),
         ReportRun(report_date=datetime.now().date(), status="failed", started_at=_ago(hours=1), finished_at=_ago(hours=1), error="no font"))
    st = monitoring.status()
    parts = {p["name"]: p for p in st["parts"]}
    assert st["state"] == "failing"
    for name in ("source", "reconciliation", "jobs", "backups", "reports"):
        assert (parts[name]["state"], parts[name]["code"]) == ("failing", "failed"), parts[name]
    assert "no route" in parts["source"]["error"] and parts["source"]["at"]  # why, and when it last worked
    assert parts["jobs"]["info"]["job"] == "retention" and parts["jobs"]["info"]["failed_24h"] == 3

    _add(companion, _run("retention", "ok", seconds=1), _run("delta", "ok", seconds=1), _run("reconcile", "ok", seconds=1))
    parts = _parts()
    assert parts["source"]["state"] == parts["reconciliation"]["state"] == "ok"
    assert (parts["jobs"]["state"], parts["jobs"]["code"]) == ("warning", "recovered")  # still told about


def test_status_notices_jobs_that_stopped_without_a_failure(companion, monkeypatch):
    monkeypatch.setattr(settings, "sync_enabled", True)
    _add(companion, _run("delta", "ok", hours=1), _run("reconcile", "ok", days=2), _run("rules", "ok", hours=4),
         ReportRun(report_date=datetime.now().date(), status="ok", started_at=_ago(days=2), finished_at=_ago(days=2)))
    parts = _parts()
    assert {parts[n]["code"] for n in ("source", "reconciliation", "jobs", "reports")} == {"late"}
    _add(companion, _run("rules", "running", hours=2))
    assert _parts()["jobs"]["code"] == "stuck"


def test_status_notifications_and_disk(companion, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "telegram_bot_token", "x")
    monkeypatch.setattr(settings, "telegram_chat_id", "1")
    _add(companion, NotificationLog(kind="telegram_daily", status="ok", created_at=_ago(days=1)))
    with companion() as s:
        assert monitoring._notifications(s)["state"] == "ok"
    _add(companion, NotificationLog(kind="telegram_daily", status="failed", error="HTTP 401"))
    part = _parts()["notifications"]
    assert (part["state"], part["error"]) == ("failing", "HTTP 401") and part["at"]

    gb = 1024**3
    assert monitoring.space_state(100 * gb, gb) == ("ok", "ok")
    assert monitoring.space_state(5 * gb, gb) == ("warning", "low_space")
    assert monitoring.space_state(gb, gb) == ("failing", "no_space")
    assert monitoring.space_state(gb // 8, 0) == ("failing", "no_space")
    monkeypatch.setattr(settings, "backups_dir", str(tmp_path / "not" / "made" / "yet"))
    assert _parts()["disk"]["info"]["free_bytes"] > 0
    monkeypatch.setattr(settings, "backup_copy_dir", str(tmp_path / "usb-unplugged"))
    assert _parts()["disk"]["code"] == "unreachable" and _parts()["disk"]["info"]["place"] == "copy"


def test_status_and_retention_are_for_the_owner(users):  # noqa: F811
    for name in ("cash1", "pharma1"):
        c = users[name]
        assert c.get("/system/status").status_code == 403 and c.get("/retention").status_code == 403
        assert c.put("/retention", json={"periods": {}, "confirm": True}).status_code == 403
        assert c.post("/users/sign-out-all").status_code == 403
    assert users["owner1"].get("/system/status").status_code == 200


# ---- 3. retention ----

def _seed_logs(sf) -> None:
    old, new = _ago(days=400), _ago(days=1)
    with sf() as s:
        for at in (old, new):
            s.add_all([
                ActivityLog(action="login", username="a", at=at),
                SyncRun(kind="delta", status="ok", started_at=at, finished_at=at),
                NotificationLog(kind="telegram_daily", status="ok", created_at=at),
                ReportRun(report_date=at.date(), status="ok", started_at=at),
                AssistantRun(question="q", tools_used=[], status="ok", asked_at=at),
                AssistantDraft(kind="task", content={}, status="dismissed", created_by="a", created_at=at),
                Task(title="t", status="done", source="manual", created_at=at, ended_at=at),
                OutboundMessage(key="daily", day=at.date(), status="sent", next_attempt_at=at, queued_at=at, updated_at=at),
            ])
        s.add(SyncRun(kind="reconcile", status="ok", started_at=old, finished_at=old))  # the only one of its kind
        s.commit()
    uid = create_user("someone", PW, "cashier")
    _add(sf, AppSession(token_hash="old", user_id=uid, expires_at=old),
         AppSession(token_hash="live", user_id=uid, created_at=old, expires_at=_ago(hours=-1)))


def _counts(sf) -> dict[str, int]:
    with sf() as s:
        return {k: s.scalar(select(func.count()).select_from(p.model)) for k, p in retention.POLICIES.items()}


def test_retention_keeps_everything_until_the_owner_decides(companion):
    _seed_logs(companion)
    before = _counts(companion)
    assert all(log["days"] is None for log in TestClient(app).get("/retention").json()["logs"])
    assert retention.run() == {}
    assert _counts(companion) == before


def test_retention_dry_run_matches_what_the_nightly_job_removes(companion):
    _seed_logs(companion)
    c = TestClient(app)
    periods = {k: 200 for k in retention.POLICIES}
    before = _counts(companion)
    seen = c.post("/retention/preview", json={"periods": periods}).json()["would_remove"]
    assert seen == dict.fromkeys(retention.POLICIES, 1)
    assert _counts(companion) == before  # a preview removes nothing

    assert c.put("/retention", json={"periods": periods}).status_code == 409  # not without the check
    assert c.put("/retention", json={"periods": periods, "confirm": True}).status_code == 200
    assert _counts(companion)["sync_runs"] == before["sync_runs"]  # only at night

    assert retention.run() == seen
    with companion() as s:
        assert [r.token_hash for r in s.scalars(select(AppSession))] == ["live"]
        assert s.scalar(select(func.count()).where(SyncRun.kind == "reconcile")) == 1  # the newest of a kind stays
        logged = {r.action: r for r in s.scalars(select(ActivityLog))}
        assert logged["retention_run"].detail == seen and logged["retention_run"].username == "system"
        assert logged["retention_changed"].detail["would_remove"] == seen
        assert s.scalar(select(SyncRun).where(SyncRun.kind == "retention")).rows == seen
    assert c.get("/retention").json()["last_run"]["removed"] == seen

    assert c.put("/retention", json={"periods": {"activity": None}}).status_code == 200  # keep everything again
    assert {x["key"]: x["days"] for x in c.get("/retention").json()["logs"]}["activity"] is None


def test_retention_refuses_short_periods_and_unknown_tables(companion):
    c = TestClient(app)
    for bad in ({"activity": 30}, {"assistant": 31}, {"tasks": 7}, {"messages": 6}, {"sync_runs": 0}, {"sessions": -5}, {"reports": 99999},
                {"sale_line": 400}, {"credit_entry": 400}, {"activity": "200"}, {"activity": True}):
        assert c.put("/retention", json={"periods": bad, "confirm": True}).status_code == 422, bad
        assert c.post("/retention/preview", json={"periods": bad}).status_code == 422, bad


def test_retention_keeps_open_work_and_unsettled_messages(companion):
    old = _ago(days=400)
    msg = {"next_attempt_at": old, "queued_at": old, "updated_at": old}
    with companion() as s:
        s.add(OrderDraft(request_id="used", lines=[], total=0, status="approved", purchases_seen=0))
        s.add_all([Task(title=st, status=st, source="manual", created_at=old, ended_at=None if st == "open" else old)
                   for st in ("open", "done", "cancelled")])
        s.add_all([OutboundMessage(key=st, day=old.date(), status=st, **msg)
                   for st in ("pending", "sending", "unknown", "sent", "skipped", "failed")])
        # settled long ago by its clock, but its day can still be queued: without the row it would be sent again
        s.add(OutboundMessage(key="weekly", day=date.today() - timedelta(days=outbox.CATCH_UP_DAYS), status="sent", **msg))
        for kind, status, content in (("task", "draft", {}), ("task", "confirmed", {}), ("order", "draft", {"request_id": "waiting"}),
                                      ("order", "draft", {"request_id": "used"})):
            s.add(AssistantDraft(kind=kind, status=status, content=content, created_by="a", created_at=old))
        s.commit()
        retention.write(s, {"tasks": 8, "drafts": 1, "messages": 7})
    assert retention.run() == {"tasks": 2, "drafts": 2, "messages": 3}
    with companion() as s:
        assert [t.status for t in s.scalars(select(Task))] == ["open"]
        assert {m.key for m in s.scalars(select(OutboundMessage))} == {"pending", "sending", "unknown", "weekly"}
        assert [(d.kind, d.content) for d in s.scalars(select(AssistantDraft).order_by(AssistantDraft.id))] == [
            ("task", {}), ("order", {"request_id": "waiting"})]


def test_clean_up_does_not_bring_a_finished_follow_up_back(companion):
    order = late_order(companion)
    switch(companion, ["late_orders"])
    assert templates.run_templates(companion) == {"late_orders": 1}
    with companion() as s:
        t = s.scalar(select(Task))
        t.status, t.ended_at = "done", _ago(days=100)
        s.commit()
        retention.write(s, {"tasks": 8})
    assert retention.run() == {"tasks": 0}  # the order is still late
    assert templates.run_templates(companion) == {"late_orders": 0}
    with companion() as s:
        s.get(OrderDraft, order).status = "cancelled"
        s.commit()
    assert retention.run() == {"tasks": 1}


def test_status_shows_messages_that_failed_or_may_not_have_arrived(companion, monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "x")
    monkeypatch.setattr(settings, "telegram_chat_id", "1")
    assert _parts()["notifications"]["code"] == "sends_off"
    switch(companion, sends=["daily"])
    assert _parts()["notifications"]["code"] == "never"

    def message(status, day, key="daily", **ago):
        at = _ago(**(ago or {"minutes": 1}))
        return OutboundMessage(key=key, day=date.today() - timedelta(days=day), status=status, error="lost" if status != "sent" else None,
                               next_attempt_at=at, queued_at=at, updated_at=at)
    _add(companion, message("failed", 30, days=30), NotificationLog(kind="telegram_daily", status="ok", detail="x, attempt 1"),
         message("sent", 0))
    assert _parts()["notifications"]["state"] == "ok"  # an old failure, and that kind works again
    _add(companion, message("unknown", 1), NotificationLog(kind="telegram_daily", status="failed", detail="x, attempt 1"))
    part = _parts()["notifications"]
    assert (part["state"], part["code"], part["info"]["messages_unknown"]) == ("warning", "unsure", 1)
    _add(companion, message("failed", 2))
    part = _parts()["notifications"]
    assert (part["state"], part["error"], part["info"]["messages_failed"]) == ("failing", "lost", 1)

    monkeypatch.setattr(settings, "sync_enabled", True)
    _add(companion, _run("rules", "ok", minutes=1), NotificationLog(kind="task_templates", status="failed", error="KeyError"))
    assert _parts()["jobs"]["info"]["job"] == "task_templates" and _parts()["jobs"]["state"] == "failing"


def test_retention_never_reaches_business_data(world):
    sf = world["sf"]
    service.run_delta()
    service.run_rules()
    c = TestClient(app)
    c.post("/shifts/open", json={})
    cid = c.post("/credit/customers", json={"name": "Test customer"}).json()["id"]
    c.post(f"/credit/customers/{cid}/entries", json={"kind": "charge", "amount": "10", "entry_date": "2019-01-01"})
    business = (Item, SaleLine, Alert, OrderDraft, Shift, CreditEntry, Customer, BackupRun)
    # by design: none of the six logs is one of these tables
    assert not {p.model for p in retention.POLICIES.values()} & set(business)

    def counts():
        with sf() as s:
            return [s.scalar(select(func.count()).select_from(m)) for m in business]
    before = counts()
    assert before[1] > 0 and before[5] == 1
    with sf() as s:
        retention.write(s, {k: p.min_days for k, p in retention.POLICIES.items()})
    retention.run()
    assert counts() == before


# ---- 4. access ----

def test_disabling_or_demoting_a_user_works_at_once_on_every_session(users):  # noqa: F811
    owner = users["owner1"]
    ids = {u["username"]: u["id"] for u in owner.get("/users").json()}
    phone, desk = client_for("pharma1"), users["pharma1"]
    assert phone.get("/credit/customers").status_code == desk.get("/credit/customers").status_code == 200
    owner.patch(f"/users/{ids['pharma1']}", json={"role": "cashier"})
    assert phone.get("/credit/customers").status_code == desk.get("/credit/customers").status_code == 403
    assert phone.get("/auth/me").json()["role"] == "cashier"
    owner.patch(f"/users/{ids['pharma1']}", json={"active": False})
    assert phone.get("/auth/me").status_code == desk.get("/stock").status_code == 401
    owner.patch(f"/users/{ids['pharma1']}", json={"active": True})
    assert phone.get("/auth/me").status_code == 401  # an old session does not come back to life


def test_an_open_live_stream_ends_when_access_is_taken_away(users, monkeypatch):  # noqa: F811
    owner, cash = users["owner1"], users["cash1"]
    uid = {u["username"]: u["id"] for u in owner.get("/users").json()}["cash1"]
    request = Request({"type": "http", "headers": [(b"cookie", f"pc_session={cash.cookies.get('pc_session')}".encode())]})

    async def scenario():
        stream = events_api._stream(request)
        assert "connected" in await anext(stream)
        bus.publish("alerts", {"n": 1})
        assert '"n": 1' in await anext(stream)
        await asyncio.to_thread(owner.patch, f"/users/{uid}", json={"active": False})
        bus.publish("alerts", {"n": 2})
        with pytest.raises(StopAsyncIteration):
            await anext(stream)
    asyncio.run(scenario())


def test_long_running_work_stops_when_access_changes(users):  # noqa: F811
    owner = users["owner1"]
    me = next(u for u in owner.get("/users").json() if u["username"] == "pharma1")
    user = CurrentUser(me["id"], "pharma1", "pharmacist")
    recheck(user)
    owner.patch(f"/users/{me['id']}", json={"role": "cashier"})
    with pytest.raises(HTTPException) as e:
        recheck(user)
    assert e.value.status_code == 403
    owner.patch(f"/users/{me['id']}", json={"active": False})
    with pytest.raises(HTTPException) as e:
        recheck(user)
    assert e.value.status_code == 401


def test_assistant_stops_reading_when_the_person_is_disabled_meanwhile(users, monkeypatch, companion):  # noqa: F811
    """The model service is a local stand-in; the owner disables the person while it "thinks"."""
    from fakes import FakeServer, message
    owner = users["owner1"]
    uid = next(u["id"] for u in owner.get("/users").json() if u["username"] == "pharma1")

    def reply(*_):
        owner.patch(f"/users/{uid}", json={"active": False})
        return 200, message([{"type": "tool_use", "id": "t1", "name": "get_sales", "input": {}}], "tool_use")
    fake = FakeServer(reply)
    try:
        monkeypatch.setattr(settings, "ai_enabled", True)
        monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
        monkeypatch.setenv("ANTHROPIC_BASE_URL", fake.url)
        assert users["pharma1"].post("/assistant/chat", json={"question": "How are sales?"}).status_code == 401
    finally:
        fake.close()
    with companion() as s:
        run = s.scalar(select(AssistantRun))
        assert run.status == "failed" and run.tools_used == []  # nothing was read for them


def test_sign_out_everyone_keeps_only_the_session_that_asked(users, companion):  # noqa: F811
    owner, other_owner_session = users["owner1"], client_for("owner1")
    r = owner.post("/users/sign-out-all")
    assert r.status_code == 200 and r.json() == {"ended": 3}
    for c in (users["cash1"], users["pharma1"], other_owner_session):
        assert c.get("/auth/me").status_code == 401
    assert owner.get("/auth/me").status_code == 200
    assert client_for("cash1").get("/auth/me").status_code == 200  # they can sign in again
    assert owner.get("/activity?action=signed_out_everyone").json()[0]["detail"] == {"sessions": 3}


def _try(c: TestClient, name: str, password: str = "wrong", **headers) -> int:
    return c.post("/auth/login", json={"username": name, "password": password},
                  headers={k.replace("_", "-"): v for k, v in headers.items()}).status_code


def test_logins_are_limited_per_address_over_all_names(auth_on, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "login_max_fails_per_address", 4)
    create_user("owner1", PW, "owner")
    bad, good = TestClient(app, client=("10.0.0.5", 1)), TestClient(app, client=("10.0.0.6", 1))
    # a new name every time (the limit per name never triggers), and a made-up address every time
    assert [_try(bad, f"guess{i}", x_real_ip=f"1.2.3.{i}", x_forwarded_for=f"1.2.3.{i}") for i in range(4)] == [401] * 4
    assert _try(bad, "owner1", PW, x_real_ip="9.9.9.9") == 429
    assert _try(good, "owner1", PW) == 200  # other devices go on
    monkeypatch.setattr(settings, "login_max_fails_per_address", 0)
    assert _try(bad, "owner1", PW) == 200


def test_real_address_is_taken_only_from_our_own_proxy(auth_on, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "login_max_fails_per_address", 2)
    monkeypatch.setattr(settings, "trusted_proxy", socket.gethostname())  # this container plays nginx
    proxy_ip = socket.gethostbyname(socket.gethostname())
    create_user("owner1", PW, "owner")
    nginx, direct = TestClient(app, client=(proxy_ip, 1)), TestClient(app, client=("10.0.0.7", 1))
    assert [_try(nginx, f"g{i}", x_real_ip="192.168.1.50") for i in range(3)] == [401, 401, 429]
    assert _try(nginx, "owner1", PW, x_real_ip="192.168.1.51") == 200  # another device behind the same proxy
    assert [_try(direct, f"h{i}", x_real_ip=f"192.168.1.{i}") for i in range(3)] == [401, 401, 429]


# ---- 5. plans ----

def test_core_plan_hides_modules_and_keeps_their_data(companion, monkeypatch):
    c = TestClient(app)
    assert not any(st["reason"] == "deployment" for st in c.get("/features").json().values())  # default: everything on
    c.post("/credit/customers", json={"name": "Test customer"})
    monkeypatch.setattr(settings, "product_plan", "core")
    st = c.get("/features").json()
    assert {n for n, x in st.items() if x["reason"] == "deployment"} == set(features.MODULES) - features.CORE_PLAN
    assert c.get("/credit/customers").status_code == 404
    c.put("/features", json={"credit": True})  # the owner cannot switch it on
    assert c.get("/credit/customers").status_code == 404
    with companion() as s:
        assert s.scalar(select(func.count(Customer.id))) == 1
    monkeypatch.setattr(settings, "product_plan", "professional")
    assert len(c.get("/credit/customers").json()["customers"]) == 1  # all there again
    with pytest.raises(ValueError):
        Settings(product_plan="gold")  # a typing mistake is an error, not a silent plan


def test_ai_allowance_caps_the_owners_setting(companion, monkeypatch):
    c = TestClient(app)
    c.put("/settings", json={"assistant_daily_questions": 100, "assistant_daily_tokens": 0})
    assert c.get("/settings").json()["assistant_daily_questions"] == 100
    monkeypatch.setattr(settings, "ai_max_daily_questions", 20)
    monkeypatch.setattr(settings, "ai_max_daily_tokens", 5000)
    got = c.get("/settings").json()
    assert (got["assistant_daily_questions"], got["assistant_daily_tokens"]) == (20, 5000)  # 0 = no limit is capped too
    c.put("/settings", json={"assistant_daily_questions": 7})
    monkeypatch.setattr(settings, "ai_max_monthly_tokens", 1000)
    assert c.get("/settings").json()["assistant_monthly_tokens"] == 1000  # no limit of the owner's own
    for own, effective in ((5000, 1000), (300, 300)):
        c.put("/settings", json={"assistant_monthly_tokens": own})
        assert c.get("/settings").json()["assistant_monthly_tokens"] == effective
    with companion() as s:
        assert appsettings.read_settings(s)["assistant_daily_questions"] == 7  # lower is the owner's choice


# ---- 6. without the source, and no caching ----

def test_dashboard_works_while_the_source_is_down(world, monkeypatch):
    service.run_delta()
    service.run_rules()
    c = TestClient(app)
    paths = ("/alerts/summary", "/stock", "/sales/overview", "/orders/suggestions", "/reports/daily", "/kpi", "/settings")
    paths = [p for p in paths if c.get(p).status_code == 200]
    assert len(paths) >= 6
    before = c.get("/stock").json()
    monkeypatch.setattr(settings, "legacy_db_url", "postgresql://legacy_ro:x@127.0.0.1:1/fake_legacy_test")
    monkeypatch.setattr(settings, "sync_enabled", True)
    with pytest.raises(Exception):
        service.run_delta()
    for p in paths:
        assert c.get(p).status_code == 200, p
    assert c.get("/stock").json() == before
    assert c.get("/sync/status").json()["state"] == "failing"
    assert c.post("/shifts/open", json={}).status_code == 201  # the companion's own records go on
    part = _parts()["source"]
    assert part["code"] == "failed" and part["at"]


def test_nothing_from_the_api_may_be_cached(users):  # noqa: F811
    owner = users["owner1"]
    for path in ("/stock", "/auth/me", "/reports/daily.pdf", "/orders/export.xlsx", "/health", "/does-not-exist"):
        assert owner.get(path).headers["cache-control"] == "no-store", path
    assert TestClient(app).get("/stock").headers["cache-control"] == "no-store"  # the refusal too
