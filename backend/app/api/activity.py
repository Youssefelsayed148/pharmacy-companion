from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.auth import require
from app.db import get_session_factory
from app.models import ActivityLog

router = APIRouter(dependencies=[Depends(require("owner"))])


@router.get("/activity")
def activity(limit: int = 100, action: str | None = None) -> list[dict]:
    """Newest first. Append-only: nothing here can be edited or deleted through the API."""
    with get_session_factory()() as s:
        q = select(ActivityLog).order_by(ActivityLog.id.desc()).limit(min(limit, 500))
        if action:
            q = q.where(ActivityLog.action == action)
        return [{"id": a.id, "at": a.at.isoformat(), "username": a.username, "role": a.role, "action": a.action,
                 "target": a.target, "detail": a.detail} for a in s.scalars(q)]
