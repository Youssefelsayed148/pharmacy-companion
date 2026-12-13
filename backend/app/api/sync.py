from app.auth import Cashier
from datetime import datetime, timezone

from fastapi import APIRouter
from sqlalchemy import select

from app.config import settings
from app.db import get_session_factory
from app.models import SyncRun

router = APIRouter()


def _run_info(run: SyncRun | None) -> dict | None:
    if run is None:
        return None
    return {
        "kind": run.kind,
        "status": run.status,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "error": run.error,
        "detail": run.detail,
    }


@router.get("/sync/status", dependencies=[Cashier])
def sync_status() -> dict:
    """Last synced time plus a clear state: ok, late, failing or never."""
    with get_session_factory()() as s:
        def latest(kind: str, status: str | None = None) -> SyncRun | None:
            q = select(SyncRun).where(SyncRun.kind == kind, SyncRun.status != "running")
            if status:
                q = q.where(SyncRun.status == status)
            return s.scalars(q.order_by(SyncRun.started_at.desc()).limit(1)).first()

        last_ok = latest("delta", "ok")
        last_delta = latest("delta")
        last_reconcile = latest("reconcile")
        age = (
            (datetime.now(timezone.utc) - last_ok.finished_at).total_seconds() if last_ok else None
        )
        if (last_delta and last_delta.status == "failed") or (
            last_reconcile and last_reconcile.status == "failed"
        ):
            state = "failing"
        elif last_ok is None:
            state = "never"
        elif age > settings.sync_late_seconds:
            state = "late"
        else:
            state = "ok"
        return {
            "state": state,
            "last_synced_at": last_ok.finished_at if last_ok else None,
            "seconds_since_last_sync": age,
            "late_after_seconds": settings.sync_late_seconds,
            "last_delta": _run_info(last_delta),
            "last_reconcile": _run_info(last_reconcile),
        }
