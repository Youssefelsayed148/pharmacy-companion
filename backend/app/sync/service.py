"""Runs a sync or reconciliation with the real settings. One run at a time."""
import logging
import threading

from sqlalchemy import select

from app.adapters.postgres import PostgresAdapter
from app.config import settings
from datetime import datetime, timezone

from app.db import get_session_factory
from app.events import bus
from app.mapping import load_mapping
from app.models import MappingVersion
from app.sync.delta import delta_sync
from app.sync.reconcile import reconcile
from app.rules.engine import run_rules as _run_rules
from app.sync.runlog import run_logged

log = logging.getLogger("sync")
_lock = threading.Lock()
_rules_lock = threading.Lock()


def _record_mapping_version(session_factory, mapping, content_hash: str) -> None:
    with session_factory() as s:
        known = s.scalar(
            select(MappingVersion.id).where(
                MappingVersion.name == mapping.name, MappingVersion.content_hash == content_hash
            )
        )
        if known is None:
            s.add(MappingVersion(name=mapping.name, content_hash=content_hash))
            s.commit()


def _run(kind: str, work):
    sf = get_session_factory()
    adapter = PostgresAdapter(settings.legacy_db_url, settings.legacy_timeout_ms)

    def job():
        mapping, content_hash = load_mapping(settings.mapping_path)
        _record_mapping_version(sf, mapping, content_hash)
        return work(sf, adapter, mapping)

    with _lock:
        try:
            return run_logged(sf, kind, job)
        finally:
            adapter.close()


def run_delta() -> dict:
    counts = _run("delta", lambda sf, a, m: delta_sync(sf, a, m, settings.sync_batch_size))
    if any(counts.values()):
        bus.publish("sync", {"finished_at": datetime.now(timezone.utc).isoformat(), "rows": counts})
    return counts


def run_reconcile() -> dict:
    return _run("reconcile", lambda sf, a, m: reconcile(sf, a, m, settings.reconcile_days))


def run_rules(kinds: list[str] | None = None) -> dict:
    """Recompute alerts from the companion database (no legacy access). Logged as kind 'rules'."""
    sf = get_session_factory()
    with _rules_lock:
        result = run_logged(sf, "rules", lambda: _run_rules(sf, kinds=kinds))
    bus.publish("alerts", {"kinds": list(result)})
    return result
