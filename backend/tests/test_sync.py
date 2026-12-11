from datetime import datetime, time, timedelta

import generate as fake
import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from app.config import settings
from app.main import app
from app.models import SaleLine, SyncRun
from app.sync import service
from app.sync.delta import delta_sync
from app.sync.reconcile import reconcile

from conftest import source_sales_total


def synced_total(sf, since):
    with sf() as s:
        return s.scalar(
            select(func.coalesce(func.sum(SaleLine.quantity * SaleLine.unit_price), 0))
            .where(SaleLine.sold_at >= since)
        )


def test_reconciliation_makes_synced_sales_total_equal_source_total(world):
    w = world
    delta_sync(w["sf"], w["adapter"], w["mapping"], 200)
    # Planted in the source: an edit without a modified date, a deleted invoice, and a return.
    fake.apply_late_changes(w["admin_url"], w["today"])
    delta_sync(w["sf"], w["adapter"], w["mapping"], 200)  # only sees the return

    since = datetime.combine(w["today"] - timedelta(days=settings.reconcile_days), time.min)
    assert synced_total(w["sf"], since) != source_sales_total(w["admin_url"], since)

    reconcile(w["sf"], w["adapter"], w["mapping"], settings.reconcile_days, as_of=w["today"])

    assert synced_total(w["sf"], since) == source_sales_total(w["admin_url"], since)
    for back in range(settings.reconcile_days + 1):  # every day in the window, not just the sum
        day = w["today"] - timedelta(days=back)
        start, end = datetime.combine(day, time.min), datetime.combine(day, time.max)
        with w["sf"]() as s:
            synced = s.scalar(
                select(func.coalesce(func.sum(SaleLine.quantity * SaleLine.unit_price), 0))
                .where(SaleLine.sold_at.between(start, end))
            )
        with psycopg.connect(w["admin_url"]) as conn:
            source = conn.execute(
                'SELECT COALESCE(SUM("Qty" * "UnitPrc"), 0) FROM "tbl_SalesLines" '
                'WHERE "SaleDt" BETWEEN %s AND %s', (start, end)
            ).fetchone()[0]
        assert synced == source, day


def test_sync_is_idempotent(world):
    w = world
    first = delta_sync(w["sf"], w["adapter"], w["mapping"], 200)
    with w["sf"]() as s:
        before = s.execute(text("SELECT count(*), sum(quantity * unit_price) FROM sale_line")).one()
    second = delta_sync(w["sf"], w["adapter"], w["mapping"], 200)
    with w["sf"]() as s:
        after = s.execute(text("SELECT count(*), sum(quantity * unit_price) FROM sale_line")).one()
    assert first["sale_line"] > 200  # several batches were needed
    assert sum(second.values()) == 0
    assert before == after


def test_legacy_login_cannot_write(world):
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        with psycopg.connect(world["ro_url"]) as conn:
            conn.execute('DELETE FROM "tbl_SalesLines"')
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        world["adapter"]._connection().execute('DELETE FROM "tbl_SalesLines"')
    world["adapter"].close()


def test_failed_sync_is_logged_and_visible(world, monkeypatch):
    monkeypatch.setattr(settings, "legacy_db_url", "postgresql://legacy_ro:nope@localhost:1/fake_legacy_test")
    with pytest.raises(Exception):
        service.run_delta()
    with world["sf"]() as s:
        run = s.scalars(select(SyncRun)).one()
    assert run.status == "failed" and run.error
    status = TestClient(app).get("/sync/status").json()
    assert status["state"] == "failing"
