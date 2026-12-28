"""v2 Phase 1: feature gates on every entry point, optional source data, deletions, source checks."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal

import psycopg
import pytest
import yaml
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import features
from app.adapters.base import get_adapter
from app.auth import LOCAL
from app.assistant.tools import run_tool, tool_defs
from app.config import settings
from app.main import app
from app.models import Alert, Batch, Item, SaleLine, StockLevel, SyncRun
from app.rules.engine import run_rules
from app.sync import service
from app.sync.delta import delta_sync
from app.sync.reconcile import SuspiciousDelete, reconcile
from conftest import BACKEND

TODAY = date.today()


def seed(sf, cost=Decimal("2.00")):
    with sf() as s:
        s.add(Item(source_id="A", name="Alpha", supplier_source_id="1", min_qty=50, sell_price=Decimal("5")))
        s.add(StockLevel(source_id="A", item_source_id="A", quantity=10))
        s.add(Batch(source_id="b1", item_source_id="A", batch_no="LOT1", expiry_date=TODAY + timedelta(days=10),
                    quantity=10, unit_cost=cost))
        s.add(SaleLine(source_id="s1", invoice_no="1", item_source_id="A", batch_source_id=None, quantity=1,
                       unit_price=Decimal("5"), sold_at=datetime.combine(TODAY - timedelta(days=1), time(10))))
        s.commit()
    run_rules(sf, TODAY)


def test_a_switched_off_module_is_refused_by_every_entry_point(companion):
    seed(companion)
    client = TestClient(app)
    assert {a["kind"] for a in client.get("/alerts").json()} == {"expiry", "shortage"}
    assert client.put("/features", json={"shortage": False, "credit": False}).status_code == 200
    states = client.get("/features").json()
    assert states["orders"] == {"enabled": False, "reason": "needs:shortage"}

    assert {a["kind"] for a in client.get("/alerts").json()} == {"expiry"}
    assert client.get("/alerts?status=handled&kind=shortage").json() == []
    assert client.get("/alerts/summary").json()["items_below_minimum"] == 0
    for path in ("/orders/suggestions", "/orders/export.csv", "/orders/export.xlsx", "/credit/customers",
                 "/assistant/ask?q=order"):
        assert client.get(path).status_code == 404, path
    assert client.post("/orders/approve", json={"lines": []}).status_code == 404
    assert client.post("/credit/customers", json={"name": "x"}).status_code == 404
    assert [a["kind"] for a in client.get("/items/A").json()["alerts"]] == ["expiry"]
    assert "get_shortages" not in {t["name"] for t in tool_defs(LOCAL)}
    assert run_tool("get_shortages", {}, LOCAL) == ("That feature is switched off.", True)
    with companion() as s:  # history is kept, only hidden
        assert s.scalars(select(Alert).where(Alert.kind == "shortage")).one().status == "open"
    assert client.put("/features", json={"nonsense": True}).status_code == 422


def test_deployment_block_wins_over_the_owner(companion, monkeypatch):
    monkeypatch.setattr(settings, "features_disabled", "expiry")
    client = TestClient(app)
    client.put("/features", json={"expiry": True})
    assert client.get("/features").json()["expiry"] == {"enabled": False, "reason": "deployment"}


def test_source_without_batch_cost_shows_unknown_not_zero(companion, monkeypatch, tmp_path):
    data = yaml.safe_load(open(settings.mapping_path, encoding="utf-8"))
    del data["tables"]["batch"]["columns"]["unit_cost"]
    del data["tables"]["sale_line"]
    path = tmp_path / "partial.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    monkeypatch.setattr(settings, "mapping_path", str(path))

    states = features.states()
    assert states["sales"] == {"enabled": False, "reason": "source"}
    assert states["dead_stock"]["reason"] == "source" and states["reports"]["reason"] == "needs:sales"
    seed(companion, cost=None)
    client = TestClient(app)
    assert client.get("/sales/overview").status_code == 404
    alert = next(a for a in client.get("/alerts?kind=expiry").json())
    assert alert["value_at_risk"] is None and alert["payload"]["unit_cost"] is None
    assert client.get("/alerts/summary").json()["alerts_with_unknown_cost"] == 1
    row = client.get("/stock").json()["items"][0]
    assert row["value"] is None and row["units_30d"] is None
    assert client.get("/items/A").json()["batches"][0]["value_at_risk"] is None


def test_partial_mapping_syncs_missing_fields_as_null(world, monkeypatch, tmp_path):
    w = world
    data = yaml.safe_load(open(settings.mapping_path, encoding="utf-8"))
    del data["tables"]["batch"]["columns"]["unit_cost"]
    del data["tables"]["purchase_line"]
    path = tmp_path / "partial.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    monkeypatch.setattr(settings, "mapping_path", str(path))
    counts = service.run_delta()
    assert counts["batch"] > 0 and "purchase_line" not in counts
    with w["sf"]() as s:
        assert all(b.unit_cost is None for b in s.scalars(select(Batch)))


def test_rows_deleted_in_the_source_are_removed_by_reconciliation(world):
    w = world
    delta_sync(w["sf"], w["adapter"], w["mapping"], 500)
    with psycopg.connect(w["admin_url"]) as conn:
        gone = conn.execute('DELETE FROM "tbl_Batches" WHERE "BatchID" IN (1, 2) RETURNING "BatchID"').fetchall()
    counts = reconcile(w["sf"], w["adapter"], w["mapping"], 7, as_of=w["today"])
    assert counts["batch_removed"] == len(gone) == 2
    with w["sf"]() as s:
        assert not {"1", "2"} & set(s.scalars(select(Batch.source_id)))

    with psycopg.connect(w["admin_url"]) as conn:  # an emptied table looks like a fault, not a deletion
        conn.execute('DELETE FROM "tbl_Batches"')
    with pytest.raises(SuspiciousDelete):
        reconcile(w["sf"], w["adapter"], w["mapping"], 7, as_of=w["today"])
    with w["sf"]() as s:
        assert s.scalar(select(Batch.id).limit(1)) is not None


def test_source_check_reads_only_and_reports_problems(world, monkeypatch):
    w = world
    client = TestClient(app)
    assert client.post("/source/check").json() == {"ok": True, "error": None, "missing": [], "writable": [], "clock_off_minutes": 0}
    monkeypatch.setattr(settings, "legacy_db_url", w["admin_url"])  # a login that can write must fail the check
    bad = client.post("/source/check").json()
    assert bad["ok"] is False and "tbl_Items" in bad["writable"]
    with pytest.raises(ValueError, match="no connector"):
        get_adapter("mssql://x", 1000)


def test_a_second_source_cannot_share_the_database(world, monkeypatch):
    service.run_delta()
    monkeypatch.setattr(settings, "source_key", "branch-2")
    with pytest.raises(RuntimeError, match="separate companion database"):
        service.run_delta()
    with world["sf"]() as s:
        assert s.scalars(select(SyncRun).order_by(SyncRun.id.desc())).first().status == "failed"


def test_migrations_go_down_and_up_again(companion):
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    command.downgrade(cfg, "0010")
    command.upgrade(cfg, "head")
