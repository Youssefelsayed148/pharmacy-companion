"""Every sync run is logged to sync_run. Failures are recorded and re-raised, never swallowed."""
from datetime import datetime, timezone

from app.config import settings
from app.models import SyncRun


def _now() -> datetime:
    return datetime.now(timezone.utc)


def run_logged(session_factory, kind: str, fn, mapping_hash: str | None = None):
    """Run fn() and record the outcome in its own transaction. Returns fn's result (a dict)."""
    with session_factory() as s:
        run = SyncRun(kind=kind, status="running", started_at=_now(), source_key=settings.source_key,
                      mapping_hash=mapping_hash)
        s.add(run)
        s.commit()
        run_id = run.id
    try:
        result = fn()
    except Exception as exc:
        with session_factory() as s:
            run = s.get(SyncRun, run_id)
            run.status = "failed"
            run.finished_at = _now()
            run.error = f"{type(exc).__name__}: {exc}"[:2000]
            run.detail = getattr(exc, "detail", None)
            s.commit()
        raise
    with session_factory() as s:
        run = s.get(SyncRun, run_id)
        run.status = "ok"
        run.finished_at = _now()
        run.rows = result
        s.commit()
    return result
