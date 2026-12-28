"""Installation status and log retention. Owner only."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StrictInt
from sqlalchemy import select

from app import monitoring, retention
from app.auth import CurrentUser, Owner, log_activity, require
from app.db import get_session_factory
from app.models import SyncRun

router = APIRouter(dependencies=[Owner])


class Periods(BaseModel):
    periods: dict[str, StrictInt | None]  # days; null = keep everything


class PeriodsIn(Periods):
    confirm: bool = False


@router.get("/system/status")
def system_status() -> dict:
    return monitoring.status()


@router.get("/retention")
def get_retention() -> dict:
    with get_session_factory()() as s:
        last = s.scalar(select(SyncRun).where(SyncRun.kind == "retention").order_by(SyncRun.id.desc()).limit(1))
        return {"logs": retention.overview(s), "last_run": last and {
            "status": last.status, "started_at": last.started_at.isoformat(), "removed": last.rows, "error": last.error}}


def _count(periods: dict) -> dict[str, int]:
    try:
        with get_session_factory()() as s:
            return retention.count(s, periods)
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@router.post("/retention/preview")
def preview(body: Periods) -> dict:
    """How many rows these periods would remove. Changes nothing."""
    return {"would_remove": _count(body.periods)}


@router.put("/retention")
def put_retention(body: PeriodsIn, me: CurrentUser = Depends(require("owner"))) -> dict:
    """Save the periods. Setting a period needs `confirm`, after the preview. Rows go at the next nightly run."""
    counts = _count(body.periods)
    if any(d is not None for d in body.periods.values()) and not body.confirm:
        raise HTTPException(409, "check what would be removed first, then confirm")
    with get_session_factory()() as s:
        before = retention.read(s)
        retention.write(s, body.periods)
    log_activity(me, "retention_changed", None,
                 {"before": {k: before[k] for k in body.periods}, "after": body.periods, "would_remove": counts})
    return get_retention()
