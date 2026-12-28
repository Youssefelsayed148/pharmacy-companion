"""Tests run against REAL databases (no mocks): a fake legacy database and a companion test database.

Required environment (see README): TEST_DATABASE_URL (database name must end with _test),
TEST_LEGACY_ADMIN_URL and TEST_LEGACY_RO_URL (database name must start with fake_legacy).
"""
import os
import sys
from datetime import date
from pathlib import Path

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(ROOT / "fake_legacy"))


def _need(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        pytest.exit(f"{name} is not set. See the Tests section of README.md.", returncode=2)
    return value


TEST_DB = _need("TEST_DATABASE_URL")
LEGACY_ADMIN = _need("TEST_LEGACY_ADMIN_URL")
LEGACY_RO = _need("TEST_LEGACY_RO_URL")
if not TEST_DB.split("?")[0].rstrip("/").endswith("_test"):
    pytest.exit("TEST_DATABASE_URL must point to a database whose name ends with _test", returncode=2)

# Must be set before the app is imported: the app reads its settings at import time.
os.environ["DATABASE_URL"] = TEST_DB
os.environ["LEGACY_DB_URL"] = LEGACY_RO
os.environ["AUTH_REQUIRED"] = "false"  # older tests call the API without logging in; tests/test_security.py turns it on

import generate as fake  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.adapters.postgres import PostgresAdapter  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import get_engine, get_session_factory  # noqa: E402
from app.mapping import load_mapping  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def migrated():
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    command.upgrade(cfg, "head")


@pytest.fixture
def world():
    """Fresh fake legacy data (small) and an empty companion database."""
    today = date.today()
    ro_password = conninfo_to_dict(LEGACY_RO)["password"]
    fake.generate(LEGACY_ADMIN, ro_password, today=today, n_items=60, n_suppliers=5, days=30)
    with get_engine().begin() as c:
        c.execute(text(
            "TRUNCATE task, assistant_draft, outbound_message, item_rule, supplier_rule, order_event, supplier, item, batch, stock_level, sale_line, purchase_line, "
            "sync_cursor, sync_run, mapping_version, alert, alert_action, settings, kpi_snapshot, order_draft, report_run, shift, credit_entry, customer, supplier_invoice, supplier_payment, notification_log, assistant_run, backup_run, activity_log, app_session, app_user RESTART IDENTITY CASCADE"
        ))
    mapping, _ = load_mapping(settings.mapping_path)
    adapter = PostgresAdapter(LEGACY_RO, settings.legacy_timeout_ms)
    yield {
        "today": today,
        "sf": get_session_factory(),
        "adapter": adapter,
        "mapping": mapping,
        "admin_url": LEGACY_ADMIN,
        "ro_url": LEGACY_RO,
    }
    adapter.close()


def source_sales_total(admin_url: str, since) -> "object":
    """Independent source total, straight from the fake database."""
    with psycopg.connect(admin_url) as conn:
        return conn.execute(
            'SELECT COALESCE(SUM("Qty" * "UnitPrc"), 0) FROM "tbl_SalesLines" WHERE "SaleDt" >= %s',
            (since,),
        ).fetchone()[0]


@pytest.fixture
def companion():
    """Empty companion database and a session factory (for hand-seeded rule tests)."""
    with get_engine().begin() as c:
        c.execute(text(
            "TRUNCATE task, assistant_draft, outbound_message, item_rule, supplier_rule, order_event, supplier, item, batch, stock_level, sale_line, purchase_line, "
            "sync_cursor, sync_run, mapping_version, alert, alert_action, settings, kpi_snapshot, order_draft, report_run, shift, credit_entry, customer, supplier_invoice, supplier_payment, notification_log, assistant_run, backup_run, activity_log, app_session, app_user RESTART IDENTITY CASCADE"
        ))
    return get_session_factory()
