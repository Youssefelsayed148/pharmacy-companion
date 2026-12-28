"""Owner switches for task templates and scheduled Telegram messages, and what happened to each message."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.auth import CurrentUser, Owner, log_activity, require
from app.automation import config
from app.db import get_session_factory
from app.features import states
from app.models import OutboundMessage

router = APIRouter(dependencies=[Owner])


class AutomationIn(BaseModel):
    templates: dict[str, bool] = {}
    sends: dict[str, bool] = {}


@router.get("/automation")
def get_automation() -> dict:
    with get_session_factory()() as s:
        st = states(s)
        messages = s.scalars(select(OutboundMessage).order_by(OutboundMessage.queued_at.desc(), OutboundMessage.id.desc()).limit(30))
        return {**config.read(s), "tasks": st["tasks"], "telegram": st["telegram"],
                "template_modules": {k: st[m]["enabled"] for k, m in config.TEMPLATES.items()},
                "messages": [{k: getattr(m, k) for k in ("id", "key", "day", "status", "attempts", "next_attempt_at", "error", "updated_at")}
                             for m in messages]}


@router.put("/automation")
def put_automation(body: AutomationIn, user: CurrentUser = Depends(require("owner"))) -> dict:
    unknown = sorted(set(body.templates) - set(config.TEMPLATES) | set(body.sends) - set(config.SENDS))
    if unknown:
        raise HTTPException(422, f"unknown: {', '.join(unknown)}")
    with get_session_factory()() as s:
        config.write(s, body.model_dump())
    log_activity(user, "automation_changed", None, body.model_dump())
    return get_automation()


@router.post("/automation/messages/{message_id}/retry")
def retry_message(message_id: int, user: CurrentUser = Depends(require("owner"))) -> dict:
    """Send a failed message again, or one whose outcome is unknown: the owner first checks that it did not arrive."""
    with get_session_factory()() as s:
        m = s.get(OutboundMessage, message_id, with_for_update=True)
        if m is None:
            raise HTTPException(404, "message not found")
        if m.status not in ("failed", "unknown"):
            raise HTTPException(409, f"the message is {m.status}")
        now = datetime.now(timezone.utc)
        m.status, m.attempts, m.next_attempt_at, m.queued_at, m.updated_at = "pending", 0, now, now, now
        s.commit()
    log_activity(user, "message_retried", str(message_id))
    return {"id": message_id, "status": "pending"}
