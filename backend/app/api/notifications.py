from fastapi import Depends
from app.auth import Cashier, CurrentUser, Owner, log_activity, require
from datetime import date as Date

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app.config import settings
from app.db import get_session_factory
from app.features import enabled, refuse, require_feature
from app.models import NotificationLog
from app.notify import telegram

router = APIRouter()


@router.get("/notifications/status", dependencies=[Cashier])
def status() -> dict:
    """What optional features are switched on. Never returns a token or key."""
    return {"telegram_configured": enabled("telegram"), "ai_enabled": enabled("ai_assistant")}


@router.post("/notifications/telegram/daily", dependencies=[require_feature("reports")])
def send_daily(day: Date | None = Query(None, alias="date"), user: CurrentUser = Depends(require("owner"))) -> dict:
    if not telegram.configured():
        raise HTTPException(409, "Telegram is not configured")
    refuse("telegram")
    try:
        result = telegram.send_daily(get_session_factory(), day or Date.today())
        log_activity(user, "telegram_daily_sent", result["date"])
        return result
    except telegram.TelegramError as exc:
        raise HTTPException(502, str(exc))


@router.get("/notifications/log", dependencies=[Owner])
def log(limit: int = 30) -> list[dict]:
    with get_session_factory()() as s:
        rows = s.scalars(select(NotificationLog).order_by(NotificationLog.id.desc()).limit(min(limit, 200)))
        return [{"id": r.id, "kind": r.kind, "status": r.status, "detail": r.detail, "error": r.error,
                 "created_at": r.created_at.isoformat()} for r in rows]
