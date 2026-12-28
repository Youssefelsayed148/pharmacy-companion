"""Phase 5: Telegram daily report and the free-text assistant. Far ends are local fakes; our code runs for real."""
import json
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.models import AssistantRun, Customer, CreditEntry, NotificationLog, SaleLine
from app.notify import telegram
from fakes import FakeServer, message

TODAY = date.today()
TOKEN = "123456:SECRET-TOKEN-VALUE"


def D(s):
    return Decimal(s)


def seed_sales(sf):
    with sf() as s:  # today 3 x 10.00 + 2 x 5.50 = 41.00; same weekday last week 4 x 12.50 = 50.00
        s.add(SaleLine(source_id="a", invoice_no="1", item_source_id="A", quantity=3, unit_price=D("10"), sold_at=datetime.combine(TODAY, datetime.min.time()) + timedelta(hours=9)))
        s.add(SaleLine(source_id="b", invoice_no="1", item_source_id="A", quantity=2, unit_price=D("5.50"), sold_at=datetime.combine(TODAY, datetime.min.time()) + timedelta(hours=9)))
        s.add(SaleLine(source_id="c", invoice_no="2", item_source_id="A", quantity=4, unit_price=D("12.50"), sold_at=datetime.combine(TODAY - timedelta(days=7), datetime.min.time()) + timedelta(hours=9)))
        s.commit()


def test_daily_text_by_hand():
    data = {"date": "2026-01-05", "sales_total": "41.00", "change_pct": -18.0, "lines": 2, "invoices": 1,
            "currency": None, "attention": [{"kind": "expiry", "item_name": "Zinc", "value_at_risk": "99.50"}]}
    assert telegram.format_daily_text(data, None) == (
        "[Pharmacy name] - daily report 2026-01-05\n"
        "Sales: 41.00 (-18.0% vs same weekday last week)\n"
        "Invoices: 1, lines: 2\n"
        "Needs attention:\n"
        "- Expiring: Zinc - at risk 99.50")


def test_telegram_daily_sends_message_and_pdf_and_logs(companion, monkeypatch):
    seed_sales(companion)
    fake = FakeServer(lambda rec, srv: (200, {"ok": True, "result": {}}))
    monkeypatch.setattr(settings, "telegram_bot_token", TOKEN)
    monkeypatch.setattr(settings, "telegram_chat_id", "42")
    monkeypatch.setattr(settings, "telegram_api_base", fake.url)
    try:
        assert telegram.send_daily(companion, TODAY)["status"] == "ok"
    finally:
        fake.close()
    msg, doc = fake.requests
    assert msg["path"] == f"/bot{TOKEN}/sendMessage" and doc["path"] == f"/bot{TOKEN}/sendDocument"
    sent = json.loads(msg["body"])
    assert sent["chat_id"] == "42"
    assert "Sales: 41.00 (-18.0% vs same weekday last week)" in sent["text"]  # figures equal the source sales
    assert b"%PDF" in doc["body"] and b'filename="daily-' in doc["body"]
    with companion() as s:
        log = s.query(NotificationLog).one()
        assert (log.kind, log.status, log.error) == ("telegram_daily", "ok", None)


def test_telegram_failure_is_logged_and_hides_the_token(companion, monkeypatch):
    fake = FakeServer(lambda rec, srv: (401, {"ok": False, "description": f"Unauthorized {TOKEN}"}))
    monkeypatch.setattr(settings, "telegram_bot_token", TOKEN)
    monkeypatch.setattr(settings, "telegram_chat_id", "42")
    monkeypatch.setattr(settings, "telegram_api_base", fake.url)
    try:
        with pytest.raises(telegram.TelegramError):
            telegram.send_daily(companion, TODAY)
    finally:
        fake.close()
    with companion() as s:
        log = s.query(NotificationLog).one()
        assert log.status == "failed" and "401" in log.error and TOKEN not in log.error
    r = TestClient(app).get("/notifications/log").json()
    assert r[0]["status"] == "failed" and TOKEN not in json.dumps(r)


def test_status_never_returns_secrets(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", TOKEN)
    monkeypatch.setattr(settings, "telegram_chat_id", "42")
    body = TestClient(app).get("/notifications/status").json()
    assert body == {"telegram_configured": True, "ai_enabled": settings.ai_enabled} and TOKEN not in json.dumps(body)


# ---- assistant ----

def anthropic_fake(script):
    """script(request_json, n) -> (status, payload)"""
    def responder(rec, srv):
        return script(json.loads(rec["body"]), len(srv.requests))
    return FakeServer(responder)


@pytest.fixture
def ai(monkeypatch):
    monkeypatch.setattr(settings, "ai_enabled", True)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")


def point_at(monkeypatch, fake):
    monkeypatch.setenv("ANTHROPIC_BASE_URL", fake.url)


def test_assistant_is_off_by_default(companion, monkeypatch):
    monkeypatch.setattr(settings, "ai_enabled", False)
    assert TestClient(app).post("/assistant/chat", json={"question": "hi"}).status_code == 503


def test_assistant_runs_tools_for_real_and_answers_from_their_results(companion, ai, monkeypatch):
    seed_sales(companion)

    def script(req, n):
        if n == 1:  # model asks for today's sales
            return 200, message([{"type": "tool_use", "id": "tu1", "name": "get_sales", "input": {}}], "tool_use")
        last = req["messages"][-1]["content"][0]
        assert last["type"] == "tool_result" and last["tool_use_id"] == "tu1"
        total = json.loads(last["content"])["pharmacy_data"]["today"]["total"]  # the real tool result from the real database
        return 200, message([{"type": "text", "text": f"مبيعات اليوم {total}"}], "end_turn")

    fake = anthropic_fake(script)
    point_at(monkeypatch, fake)
    try:
        r = TestClient(app).post("/assistant/chat", json={"question": "كم مبيعات اليوم؟"}).json()
    finally:
        fake.close()
    assert r["answer"] == "مبيعات اليوم 41.00" and r["tools_used"] == [{"name": "get_sales", "input": {}}]
    first = json.loads(fake.requests[0]["body"])
    assert {t["name"] for t in first["tools"]} >= {"get_sales", "get_expiring", "get_shortages", "get_dead_stock",
                                                  "find_item", "get_customer_credit", "get_supplier_dues"}
    assert "language of the question" in first["system"]
    with companion() as s:
        run = s.query(AssistantRun).one()
        assert (run.status, run.input_tokens, run.output_tokens) == ("ok", 20, 10) and run.question.startswith("كم")


def test_assistant_refusal_and_service_error_are_logged(companion, ai, monkeypatch):
    fake = anthropic_fake(lambda req, n: (200, message([], "refusal")))
    point_at(monkeypatch, fake)
    try:
        r = TestClient(app).post("/assistant/chat", json={"question": "x"}).json()
    finally:
        fake.close()
    assert r["refused"] is True
    fake = anthropic_fake(lambda req, n: (400, {"type": "error", "error": {"type": "invalid_request_error", "message": "bad"}}))
    point_at(monkeypatch, fake)
    try:
        assert TestClient(app).post("/assistant/chat", json={"question": "y"}).status_code == 502
    finally:
        fake.close()
    with companion() as s:
        assert [r.status for r in s.query(AssistantRun).order_by(AssistantRun.id)] == ["refused", "failed"]


def test_tools_do_not_expose_customer_names_and_bad_input_is_an_error_result(companion):
    from app.assistant.tools import run_tool
    from app.auth import LOCAL
    with companion() as s:
        c = Customer(name="Zed Secretname")
        s.add(c)
        s.flush()
        s.add(CreditEntry(customer_id=c.id, kind="charge", amount=D("75"), entry_date=TODAY))
        s.commit()
    text, err = run_tool("get_customer_credit", {}, LOCAL)
    assert not err and "Secretname" not in text and json.loads(text)["pharmacy_data"]["total_owed"] == "75.00"
    assert run_tool("get_sales", {"date": "not-a-date"}, LOCAL)[1] is True
    assert run_tool("drop_tables", {}, LOCAL)[1] is True
