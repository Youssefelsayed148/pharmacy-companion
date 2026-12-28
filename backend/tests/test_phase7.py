"""Phase 7: encrypted dumps, second backup copy, cashier-safe assistant answers, daily assistant caps.
Real PostgreSQL, real pg_dump/pg_restore and the real `age` tool. Only the model service is a local fake."""
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app import backup
from app.auth import create_user
from app.config import settings
from app.models import AssistantRun, BackupRun
from fakes import FakeServer, message
from test_security import PW, _admin_conn, client_for  # noqa: F401  (shared helpers)

DB = os.environ.get("TEST_DATABASE_URL", "")


@pytest.fixture
def age_keys(tmp_path):
    ident = tmp_path / "owner-key.txt"
    out = subprocess.run(["age-keygen", "-o", str(ident)], capture_output=True, text=True, check=True)
    public = (out.stderr + out.stdout).split("Public key:")[1].split()[0]
    other = tmp_path / "other-key.txt"
    subprocess.run(["age-keygen", "-o", str(other)], capture_output=True, check=True)
    return public, str(ident), str(other)


def _restore_ok(dump: str, identity: str | None) -> list:
    import psycopg
    with _admin_conn() as c:
        c.execute("drop database if exists companion_p7_check")
        c.execute("create database companion_p7_check")
    target = DB.replace("/companion_test", "/companion_p7_check")
    try:
        backup.restore(dump, target, identity_file=identity)
        with psycopg.connect(target.replace("+psycopg", "")) as c:
            return c.execute("select count(*) from information_schema.tables where table_schema='public'").fetchall()
    finally:
        with _admin_conn() as c:
            c.execute("drop database if exists companion_p7_check")


# ---- item 2: encrypted dumps ----

def test_encrypted_backup_is_not_readable_without_the_key_and_restores_with_it(companion, tmp_path, age_keys):
    public, ident, other = age_keys
    out = backup.run_backup(DB, str(tmp_path / "b"), recipient=public, copy_dir="")
    path = tmp_path / "b" / out["file_name"]
    assert out["encrypted"] and path.name.endswith(".dump.age")
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    assert not list((tmp_path / "b").glob("*.dump"))  # no plain copy was left on disk
    head = path.read_bytes()[:40]
    assert b"PGDMP" not in head and head.startswith(b"age-encryption.org")
    with pytest.raises(RuntimeError, match="encrypted"):
        backup.restore(str(path), DB.replace("/companion_test", "/x"))  # no key given
    with pytest.raises(RuntimeError, match="decrypt"):
        _restore_ok(str(path), other)  # somebody else's key
    assert _restore_ok(str(path), ident)[0][0] > 5  # the right key brings the tables back


def test_bad_recipient_is_a_recorded_failure_and_leaves_no_file(companion, tmp_path):
    with pytest.raises(RuntimeError, match="age1"):
        backup.run_backup(DB, str(tmp_path), recipient="--not-a-key")
    assert list(tmp_path.iterdir()) == [] and backup.status()["state"] == "failing"


def test_unencrypted_backups_still_work_and_prune_both_kinds(companion, tmp_path, age_keys):
    public, _, _ = age_keys
    backup.run_backup(DB, str(tmp_path), keep=2, recipient="")
    for _ in range(2):
        backup.run_backup(DB, str(tmp_path), keep=2, recipient=public)
    assert len(list(tmp_path.glob("companion-*"))) == 2  # the oldest (plain) file was pruned among the encrypted


# ---- item 1: second copy ----

def test_second_copy_is_made_private_and_pruned(companion, tmp_path):
    for _ in range(3):
        out = backup.run_backup(DB, str(tmp_path / "a"), keep=2, recipient="", copy_dir=str(tmp_path / "usb"))
    assert out["copy_error"] is None
    copies = sorted((tmp_path / "usb").glob("companion-*"))
    assert [c.name for c in copies] == sorted(c.name for c in (tmp_path / "a").glob("companion-*"))
    assert len(copies) == 2 and all(oct(c.stat().st_mode & 0o777) == "0o600" for c in copies)
    assert not list((tmp_path / "usb").glob("*.part")) and backup.status()["state"] == "ok"


def test_failed_second_copy_keeps_the_backup_but_warns(companion, tmp_path):
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("x")
    out = backup.run_backup(DB, str(tmp_path / "a"), recipient="", copy_dir=str(blocker / "usb"))
    assert (tmp_path / "a" / out["file_name"]).exists() and "second copy failed" in out["copy_error"]
    st = backup.status()
    assert st["state"] == "copy_failing" and "second copy failed" in st["last_error"]
    with companion() as s:
        assert s.scalars(select(BackupRun)).one().status == "ok"  # the dump itself is good
    backup.run_backup(DB, str(tmp_path / "a"), recipient="", copy_dir=str(tmp_path / "usb"))
    assert backup.status()["state"] == "ok"  # the next good copy clears the warning


# ---- item 4: cashier answers without order totals ----

def test_cashier_never_gets_order_totals_but_pharmacist_does(companion, monkeypatch):
    monkeypatch.setattr(settings, "auth_required", True)
    monkeypatch.setattr("app.api.assistant._groups", lambda: [
        {"supplier_name": "Supplier A", "lines": [{"reason": "shortage"}, {"reason": "shortage"}, {"reason": "stockout_risk"}], "est_total": "198.75"}])
    create_user("cash1", PW, "cashier")
    create_user("pharma1", PW, "pharmacist")
    cash = client_for("cash1").get("/assistant/ask", params={"q": "order"}).json()["data"]
    pharma = client_for("pharma1").get("/assistant/ask", params={"q": "order"}).json()["data"]
    assert cash["items_below_minimum"] == 2 and cash["suppliers"] == [{"supplier_name": "Supplier A", "lines": 3}]
    assert "198.75" not in json.dumps(cash)
    assert pharma["suppliers"][0]["est_total"] == "198.75"


# ---- item 6: daily caps per user ----

@pytest.fixture
def ai(monkeypatch):
    monkeypatch.setattr(settings, "ai_enabled", True)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    fake = FakeServer(lambda rec, srv: (200, message([{"type": "text", "text": "ok"}], "end_turn")))
    monkeypatch.setenv("ANTHROPIC_BASE_URL", fake.url)
    yield fake
    fake.close()


def _ask(c):
    return c.post("/assistant/chat", json={"question": "sales today?"})


def test_question_cap_is_per_user_per_day_and_stops_before_calling_the_model(companion, ai, monkeypatch):
    monkeypatch.setattr(settings, "auth_required", True)
    monkeypatch.setattr(settings, "assistant_daily_questions", 2)
    create_user("pharma1", PW, "pharmacist")
    create_user("pharma2", PW, "pharmacist")
    one, two = client_for("pharma1"), client_for("pharma2")
    assert _ask(one).status_code == 200 and _ask(one).status_code == 200
    calls = len(ai.requests)
    blocked = _ask(one)
    assert blocked.status_code == 429 and "2 questions" in blocked.json()["detail"]
    assert len(ai.requests) == calls  # no model call, so no cost
    assert _ask(two).status_code == 200  # another person has their own allowance
    with companion() as s:  # yesterday's questions do not count
        for r in s.scalars(select(AssistantRun).where(AssistantRun.username == "pharma1")):
            r.asked_at = datetime.now(timezone.utc) - timedelta(days=1, hours=1)
        s.commit()
    assert _ask(one).status_code == 200
    with companion() as s:
        assert {r.username for r in s.scalars(select(AssistantRun))} == {"pharma1", "pharma2"}


def test_token_cap_and_owner_setting_override_and_zero_means_no_cap(companion, ai, monkeypatch):
    monkeypatch.setattr(settings, "auth_required", True)
    create_user("owner1", PW, "owner")
    create_user("pharma1", PW, "pharmacist")
    owner, pharma = client_for("owner1"), client_for("pharma1")
    # each fake answer costs 15 tokens (10 in, 5 out): a 20-token allowance allows two questions (0, then 15 used)
    assert owner.put("/settings", json={"assistant_daily_tokens": 20, "assistant_daily_questions": 0}).status_code == 200
    assert _ask(pharma).status_code == 200 and _ask(pharma).status_code == 200
    r = _ask(pharma)
    assert r.status_code == 429 and "allowance" in r.json()["detail"]
    assert owner.put("/settings", json={"assistant_daily_tokens": 0}).status_code == 200
    assert _ask(pharma).status_code == 200  # 0 = no cap
    assert owner.put("/settings", json={"assistant_daily_tokens": None}).json()["assistant_daily_tokens"] == settings.assistant_daily_tokens
    assert owner.put("/settings", json={"assistant_daily_questions": -1}).status_code == 422
    assert pharma.put("/settings", json={"assistant_daily_tokens": 1}).status_code == 403  # owner only
