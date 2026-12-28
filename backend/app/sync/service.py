"""Runs a sync or reconciliation with the real settings. One run at a time, also across processes."""
import logging
import threading

from sqlalchemy import func, select

from app.adapters.base import get_adapter
from app.config import settings
from datetime import datetime, timezone

from app.db import get_session_factory
from app.events import bus
from app.features import enabled_alert_kinds
from app.mapping import load_mapping
from app.models import Item, MappingVersion
from app.sync.delta import delta_sync
from app.sync.reconcile import reconcile
from app.rules.engine import run_rules as _run_rules
from app.sync.runlog import run_logged

log = logging.getLogger("sync")
_lock = threading.Lock()
_rules_lock = threading.Lock()
SYNC_LOCK = 720_014  # a sync started from the command line waits for the one the backend is running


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


def _refuse_mixed_sources(session_factory) -> None:
    """Alerts and joins are not yet scoped by source, so a second source must never share this database."""
    with session_factory() as s:
        other = s.scalar(select(Item.source_key).where(Item.source_key != settings.source_key).limit(1))
    if other is not None:
        raise RuntimeError(f"this database holds data from source '{other}', not '{settings.source_key}': "
                           "use a separate companion database for another source")


def _run(kind: str, work):
    sf = get_session_factory()

    def job():
        mapping, content_hash = load_mapping(settings.mapping_path)
        _record_mapping_version(sf, mapping, content_hash)
        _refuse_mixed_sources(sf)
        adapter = get_adapter(settings.legacy_db_url, settings.legacy_timeout_ms)
        try:
            return work(sf, adapter, mapping)
        finally:
            adapter.close()

    with _lock, sf() as holder:
        holder.execute(select(func.pg_advisory_xact_lock(SYNC_LOCK)))  # freed when this session ends, however it ends
        return run_logged(sf, kind, job)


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
    # alerts of a switched-off module are neither recomputed nor resolved: history is kept
    wanted = [k for k in enabled_alert_kinds() if kinds is None or k in kinds]
    with _rules_lock:
        result = run_logged(sf, "rules", lambda: _run_rules(sf, kinds=wanted) if wanted else {})
    bus.publish("alerts", {"kinds": list(result)})
    return result
