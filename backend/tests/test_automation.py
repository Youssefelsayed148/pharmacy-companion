"""v2 Phase 5: tasks, task templates and scheduled Telegram messages. Real database; only Telegram is a local fake."""
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.auth import create_user
from app.automation import config
from app.automation.outbox import due, run_outbox
from app.automation.templates import run_templates
from app.config import settings
from app.main import app
from app.models import Batch, Item, NotificationLog, OrderDraft, OutboundMessage, StockLevel, Task
from app.rules.engine import run_rules
from fakes import FakeServer
from test_security import PW, client_for

TODAY = date.today()
NOON = datetime.combine(TODAY, datetime.min.time()).replace(hour=12)
OFF = {"daily": False, "weekly": False, "monthly": False, "alerts": False}


def switch(sf, templates=(), sends=()):
    with sf() as s:
        config.write(s, {"templates": {k: True for k in templates}, "sends": {k: True for k in sends}})


def seed_expired(sf):
    with sf() as s:
        s.add(Item(source_id="A", name="Alpha", min_qty=5))
        s.add(StockLevel(source_id="A", item_source_id="A", quantity=10))
        s.add(Batch(source_id="b1", item_source_id="A", batch_no="LOT1", expiry_date=TODAY - timedelta(days=3), quantity=10, unit_cost=Decimal("2")))
        s.commit()
    run_rules(sf, TODAY)


def late_order(sf):
    with sf() as s:
        o = OrderDraft(supplier_source_id=None, lines=[{"item_source_id": "A", "item_name": "Alpha", "qty": 5}], total=Decimal("0"),
                       status="approved", approved_at=datetime.now(timezone.utc) - timedelta(days=60), purchases_seen=0)
        s.add(o)
        s.commit()
        return o.id


# ---- tasks

def test_task_roles_assignee_and_ending_twice(companion, monkeypatch):
    monkeypatch.setattr(settings, "auth_required", True)
    for name, role in (("owner1", "owner"), ("pharma1", "pharmacist"), ("cash1", "cashier")):
        create_user(name, PW, role)
    pharma, cash = client_for("pharma1"), client_for("cash1")
    assert TestClient(app).get("/tasks").status_code == 401
    assert cash.get("/tasks").status_code == 403 and cash.post("/tasks", json={"title": "x"}).status_code == 403
    assert pharma.get("/automation").status_code == 403 and pharma.put("/automation", json={"sends": {"daily": True}}).status_code == 403
    assert pharma.post("/tasks", json={"title": "   "}).status_code == 422
    assert pharma.post("/tasks", json={"title": "x", "assignee": "cash1"}).status_code == 422
    task = pharma.post("/tasks", json={"title": "Count the fridge", "assignee": "owner1", "due_on": TODAY.isoformat()}).json()
    assert (task["status"], task["source"], task["created_by"]) == ("open", "manual", "pharma1")
    assert pharma.patch(f"/tasks/{task['id']}", json={"assignee": "pharma1"}).json()["due_on"] == TODAY.isoformat()
    assert [t["id"] for t in pharma.get("/tasks", params={"assignee": "pharma1"}).json()] == [task["id"]]
    done = pharma.post(f"/tasks/{task['id']}/done").json()
    assert (done["status"], done["ended_by"]) == ("done", "pharma1")
    assert client_for("owner1").post(f"/tasks/{task['id']}/done").json()["ended_by"] == "pharma1"  # again: nothing changes
    assert pharma.post(f"/tasks/{task['id']}/cancel").status_code == 409
    assert pharma.patch(f"/tasks/{task['id']}", json={"assignee": None}).status_code == 409
    assert pharma.post("/tasks/999/done").status_code == 404


def test_tasks_feature_off_is_refused_and_makes_no_tasks(companion):
    client = TestClient(app)
    seed_expired(companion)
    switch(companion, templates=["remove_expired"])
    client.put("/features", json={"tasks": False})
    assert client.get("/tasks").status_code == 404 and client.post("/tasks", json={"title": "x"}).status_code == 404
    assert run_templates(companion) == {}


# ---- templates

def test_templates_are_off_by_default_and_make_no_duplicates(companion):
    seed_expired(companion)
    order_id = late_order(companion)
    assert run_templates(companion) == {}
    client = TestClient(app)
    assert client.put("/automation", json={"templates": {"nonsense": True}}).status_code == 422
    client.put("/automation", json={"templates": {k: True for k in config.TEMPLATES}})
    assert run_templates(companion, TODAY) == {"weekly_expiry_check": 1, "remove_expired": 1, "late_orders": 1}
    assert sum(run_templates(companion, TODAY).values()) == 0
    rows = {t["template"]: t for t in client.get("/tasks").json()}
    assert rows["remove_expired"]["data"] == {"batches": 1} and rows["late_orders"]["data"]["order_id"] == order_id

    for t in rows.values():
        client.post(f"/tasks/{t['id']}/done")
    assert sum(run_templates(companion, TODAY).values()) == 0  # done this week: not again this week
    later = run_templates(companion, TODAY + timedelta(days=7))
    assert later == {"weekly_expiry_check": 1, "remove_expired": 1, "late_orders": 0}  # one task per late order, ever
    assert sum(run_templates(companion, TODAY + timedelta(days=14)).values()) == 0  # the open ones are not piled up


def test_template_of_a_switched_off_module_makes_and_shows_nothing(companion):
    seed_expired(companion)
    switch(companion, templates=["remove_expired"])
    run_templates(companion)
    client = TestClient(app)
    assert len(client.get("/tasks").json()) == 1
    client.put("/features", json={"expiry": False})
    assert client.get("/tasks").json() == [] and run_templates(companion, TODAY + timedelta(days=7)) == {}


# ---- scheduled messages

def test_when_messages_are_due():
    on = {k: True for k in OFF}
    sat, fri = datetime(2026, 12, 26, 21), datetime(2026, 12, 25, 21)
    assert ("weekly", date(2026, 12, 25)) in due(sat, 21, on)
    assert ("weekly", date(2026, 12, 25)) not in due(sat.replace(hour=20), 21, on)  # before the report hour
    assert ("weekly", date(2026, 12, 25)) in due(datetime(2026, 12, 28, 9), 21, on)  # the PC was off: catch up
    assert [k for k, _ in due(datetime(2026, 12, 29, 9), 21, on) if k == "weekly"] == []  # too late
    assert [k for k, _ in due(fri, 21, on) if k == "weekly"] == []
    assert ("monthly", date(2026, 12, 31)) in due(datetime(2027, 1, 1, 21), 21, on)
    assert due(datetime(2026, 12, 25, 3), 21, on) == []  # no alerts at night
    assert due(sat, 21, OFF) == []


@pytest.fixture
def tg(monkeypatch):
    """A Telegram that answers `tg.answer`; an exception there closes the connection without an answer."""
    def responder(rec, srv):
        if srv.lose_answer:
            raise ConnectionError("fake: the answer is lost")
        return srv.answer
    fake = FakeServer(responder)
    fake.answer, fake.lose_answer = (200, {"ok": True}), False
    fake.httpd.handle_error = lambda *a: None
    monkeypatch.setattr(settings, "telegram_bot_token", "123:SECRET")
    monkeypatch.setattr(settings, "telegram_chat_id", "42")
    monkeypatch.setattr(settings, "telegram_api_base", fake.url)
    yield fake
    fake.close()


def message(sf):
    with sf() as s:
        return s.scalars(select(OutboundMessage)).one()


def test_nothing_is_sent_until_the_owner_switches_it_on(companion, tg):
    seed_expired(companion)
    assert run_outbox(companion, NOON) == {} and tg.requests == []
    switch(companion, sends=["alerts"])
    TestClient(app).put("/features", json={"telegram": False})
    assert run_outbox(companion, NOON) == {} and tg.requests == []


def test_alert_is_sent_once_per_day(companion, tg):
    seed_expired(companion)
    switch(companion, sends=["alerts"])
    assert run_outbox(companion, NOON) == {"sent": 1, "skipped": 2}  # nothing runs out, no order is late
    text = json.loads(tg.requests[0]["body"])["text"]
    assert "Expired batches still in stock: 1" in text and "Alpha" in text
    for minutes in (5, 60, 300):
        assert run_outbox(companion, NOON + timedelta(minutes=minutes)) == {}
    assert len(tg.requests) == 1
    run_outbox(companion, NOON + timedelta(days=1))
    assert len(tg.requests) == 2


def test_failed_send_is_retried_with_growing_waits_a_limited_number_of_times(companion, tg):
    switch(companion, sends=["daily"])
    TestClient(app).put("/settings", json={"report_hour": 12})
    tg.answer = (500, {"ok": False, "description": "down 123:SECRET"})
    assert run_outbox(companion, NOON) == {"pending": 1}
    assert run_outbox(companion, NOON + timedelta(minutes=4)) == {} and len(tg.requests) == 1  # waits first
    assert run_outbox(companion, NOON + timedelta(minutes=5)) == {"pending": 1}
    assert run_outbox(companion, NOON + timedelta(minutes=20)) == {"pending": 1}
    assert run_outbox(companion, NOON + timedelta(minutes=80)) == {"failed": 1}
    assert run_outbox(companion, NOON + timedelta(minutes=600)) == {} and len(tg.requests) == 4
    with companion() as s:
        logs = list(s.scalars(select(NotificationLog)))
        assert len(logs) == 4 and all(l.status == "failed" and "SECRET" not in l.error for l in logs)
    assert message(companion).attempts == 4

    tg.answer = (200, {"ok": True})  # the owner tries again
    assert TestClient(app).post(f"/automation/messages/{message(companion).id}/retry").status_code == 200
    assert run_outbox(companion) == {"sent": 1}
    assert TestClient(app).post(f"/automation/messages/{message(companion).id}/retry").status_code == 409


def test_a_retry_does_not_repeat_the_part_that_arrived(companion, tg, monkeypatch):
    switch(companion, sends=["daily"])
    TestClient(app).put("/settings", json={"report_hour": 12})
    real = tg.httpd.RequestHandlerClass.do_POST  # the text gets through, the PDF fails once

    def do_post(handler):
        tg.answer = (500, {"ok": False}) if handler.path.endswith("sendDocument") and len(tg.requests) == 1 else (200, {"ok": True})
        real(handler)
    monkeypatch.setattr(tg.httpd.RequestHandlerClass, "do_POST", do_post)
    assert run_outbox(companion, NOON) == {"pending": 1}
    assert run_outbox(companion, NOON + timedelta(minutes=5)) == {"sent": 1}
    assert [r["path"].rsplit("/", 1)[1] for r in tg.requests] == ["sendMessage", "sendDocument", "sendDocument"]


def test_a_lost_answer_is_never_sent_again_by_itself(companion, tg):
    seed_expired(companion)
    switch(companion, sends=["alerts"])
    tg.lose_answer = True
    assert run_outbox(companion, NOON)["unknown"] == 1
    tg.lose_answer = False
    assert run_outbox(companion, NOON + timedelta(hours=2)) == {} and len(tg.requests) == 1


def test_a_send_cut_short_by_a_restart_is_not_repeated(companion, tg):
    switch(companion, sends=["weekly"])
    with companion() as s:
        old = NOON.astimezone() - timedelta(hours=1)
        s.add(OutboundMessage(key="weekly", day=TODAY - timedelta(days=30), status="sending", attempts=1, parts_done=0,
                              next_attempt_at=old, queued_at=old, updated_at=old))
        s.commit()
    run_outbox(companion, NOON)
    with companion() as s:
        assert s.scalar(select(OutboundMessage.status).where(OutboundMessage.day == TODAY - timedelta(days=30))) == "unknown"


def test_weekly_and_monthly_reports_are_sent_as_pdf_once(companion, tg):
    switch(companion, sends=["weekly", "monthly"])
    moment = datetime(2027, 1, 2, 22)  # a Saturday: the week ended on Friday 1 January, the month on 31 December
    assert run_outbox(companion, moment) == {"sent": 2}
    assert run_outbox(companion, moment + timedelta(hours=1)) == {}
    bodies = [r["body"] for r in tg.requests]
    assert all(b"%PDF" in b for b in bodies)
    assert b"weekly-2027-01-01.pdf" in bodies[0] and b"monthly-2026-12-31.pdf" in bodies[1]


def test_task_rows_are_untouched_by_a_second_template_run_at_the_same_moment(companion):
    from concurrent.futures import ThreadPoolExecutor
    seed_expired(companion)
    switch(companion, templates=["remove_expired", "weekly_expiry_check"])
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda _: run_templates(companion, TODAY), range(4)))
    with companion() as s:
        assert len(list(s.scalars(select(Task)))) == 2


def test_migration_keeps_a_daily_report_that_was_already_going_out(companion):
    from alembic import command
    from alembic.config import Config

    from conftest import BACKEND
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    with companion() as s:
        s.add(NotificationLog(kind="telegram_daily", status="ok"))
        s.commit()
    command.downgrade(cfg, "0014")
    command.upgrade(cfg, "head")
    with companion() as s:
        assert config.read(s)["sends"] == {**OFF, "daily": True}
