from datetime import date as Date

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app.config import settings
from app.db import get_session_factory
from app.models import NotificationLog
from app.notify import telegram

router = APIRouter()


@router.get("/notifications/status")
def status() -> dict:
    """What optional features are switched on. Never returns a token or key."""
    return {"telegram_configured": telegram.configured(), "ai_enabled": settings.ai_enabled}


@router.post("/notifications/telegram/daily")
def send_daily(day: Date | None = Query(None, alias="date")) -> dict:
    if not telegram.configured():
        raise HTTPException(409, "Telegram is not configured")
    try:
        return telegram.send_daily(get_session_factory(), day or Date.today())
    except telegram.TelegramError as exc:
        raise HTTPException(502, str(exc))


@router.get("/notifications/log")
def log(limit: int = 30) -> list[dict]:
    with get_session_factory()() as s:
        rows = s.scalars(select(NotificationLog).order_by(NotificationLog.id.desc()).limit(min(limit, 200)))
        return [{"id": r.id, "kind": r.kind, "status": r.status, "detail": r.detail, "error": r.error,
                 "created_at": r.created_at.isoformat()} for r in rows]
