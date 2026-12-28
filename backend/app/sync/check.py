"""Command-line preflight and source-load measurement. SELECT only.

    python -m app.sync check       mapping, columns and read-only login
    python -m app.sync benchmark   how long the queries the sync runs take on the source
"""
import time
from datetime import datetime, timedelta

from app.adapters.base import get_adapter
from app.config import settings
from app.mapping import DATE_FIELD, load_mapping


def check() -> dict:
    from app.api.source import check as run_check

    return run_check()


def benchmark() -> dict:
    mapping, _ = load_mapping(settings.mapping_path)
    adapter = get_adapter(settings.legacy_db_url, settings.legacy_timeout_ms)
    since = datetime.now() - timedelta(days=settings.reconcile_days)
    out = []

    def timed(name, fn):
        start = time.perf_counter()
        rows = fn()
        out.append({"query": name, "rows": len(rows), "ms": round((time.perf_counter() - start) * 1000, 1)})

    try:
        for table, tm in mapping.tables.items():
            timed(f"first batch of {table}", lambda: adapter.fetch_changed(table, tm, None, settings.sync_batch_size))
            if table in DATE_FIELD:
                timed(f"last {settings.reconcile_days} days of {table}", lambda: adapter.fetch_window(table, tm, since))
            else:
                timed(f"all keys of {table}", lambda: adapter.fetch_keys(tm))
    finally:
        adapter.close()
    return {"batch_size": settings.sync_batch_size, "timeout_ms": settings.legacy_timeout_ms, "queries": out}
