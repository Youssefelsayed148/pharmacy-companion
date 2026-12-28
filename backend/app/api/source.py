"""Source connection health, capabilities and sync history (owner only). Nothing here writes to the source."""
from datetime import datetime

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.adapters.base import get_adapter
from app.auth import Owner
from app.config import settings
from app.db import get_session_factory
from app.mapping import MappingError, load_mapping
from app.models import MODELS, SyncCursor, SyncRun

router = APIRouter(dependencies=[Owner])
CLOCK_LIMIT_MINUTES = 5


@router.get("/source")
def source() -> dict:
    """What is mapped, how much has been synced, and how far each table has been read."""
    try:
        mapping, content_hash = load_mapping(settings.mapping_path)
    except MappingError as exc:
        return {"source_key": settings.source_key, "mapping": None, "mapping_error": str(exc), "tables": []}
    with get_session_factory()() as s:
        cursors = {c.table_name: c.last_modified for c in s.scalars(
            select(SyncCursor).where(SyncCursor.source_key == settings.source_key))}
        tables = [{"table": name, "mapped": name in mapping.tables,
                   "missing_fields": sorted(set(_fields(name)) - set(mapping.tables[name].columns))
                   if name in mapping.tables else [],
                   "rows": s.scalar(select(func.count()).select_from(model)),
                   "read_up_to": cursors.get(name)} for name, model in MODELS.items()]
    return {"source_key": settings.source_key, "mapping": {"name": mapping.name, "hash": content_hash},
            "mapping_error": None, "tables": tables}


def _fields(table: str) -> list[str]:
    from app.mapping import STANDARD_FIELDS

    return STANDARD_FIELDS[table]


@router.post("/source/check")
def check() -> dict:
    """Connect now: mapped columns present, the login unable to write, and both clocks
    showing the same local time (a wrong PHARMACY_TZ moves sales to another day or shift). Error text never holds the URL."""
    adapter = None
    try:
        mapping, _ = load_mapping(settings.mapping_path)
        adapter = get_adapter(settings.legacy_db_url, settings.legacy_timeout_ms)
        missing = adapter.describe(mapping)
        writable = [] if missing else adapter.write_privileges(mapping)
        off = round((adapter.clock() - datetime.now()).total_seconds() / 60)
        return {"ok": not missing and not writable and abs(off) < CLOCK_LIMIT_MINUTES, "error": None,
                "missing": missing, "writable": writable, "clock_off_minutes": off}
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__, "missing": [], "writable": [],
                "clock_off_minutes": None}
    finally:
        if adapter is not None:
            adapter.close()


@router.get("/sync/runs")
def runs(kind: str | None = None, status: str | None = None, limit: int = Query(30, ge=1, le=200)) -> list[dict]:
    """Run history, newest first; `detail` carries the reconciliation differences."""
    q = select(SyncRun).order_by(SyncRun.id.desc()).limit(limit)
    if kind:
        q = q.where(SyncRun.kind == kind)
    if status:
        q = q.where(SyncRun.status == status)
    with get_session_factory()() as s:
        return [{"id": r.id, "kind": r.kind, "status": r.status, "started_at": r.started_at,
                 "finished_at": r.finished_at, "rows": r.rows, "error": r.error, "detail": r.detail}
                for r in s.scalars(q)]
