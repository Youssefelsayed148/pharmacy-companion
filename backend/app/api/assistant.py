"""The assistant answers four fixed questions from database queries. No language model."""
from typing import Literal

from app.auth import CurrentUser, require
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.alerts import _visible, summary
from app.api.orders import _groups
from app.api.sales import overview_for
from app.db import get_session_factory
from app.features import refuse
from app.models import Alert, Item

router = APIRouter()
QUESTION_MODULE = {"expiring": "expiry", "order": "shortage", "sales_today": "sales", "dead_stock": "dead_stock"}


def _top(kind: str, n: int = 3) -> list[tuple[Alert, str]]:
    with get_session_factory()() as s:
        alerts = list(s.scalars(
            _visible(select(Alert).where(Alert.kind == kind))
            .order_by(Alert.value_at_risk.desc().nulls_last(), Alert.id).limit(n)))
        names = {i.source_id: i.name for i in s.scalars(
            select(Item).where(Item.source_id.in_([a.item_source_id for a in alerts])))}
        return [(a, names.get(a.item_source_id, a.item_source_id)) for a in alerts]


def _money(value) -> str | None:
    return None if value is None else str(value)  # unknown stays unknown, never "None" or 0


@router.get("/assistant/ask")
def ask(q: Literal["expiring", "order", "sales_today", "dead_stock"], user: CurrentUser = Depends(require("cashier"))) -> dict:
    refuse("assistant")
    refuse(QUESTION_MODULE[q])
    if q == "expiring":
        sm = summary()
        data = {
            "by_horizon": sm["expiring_by_horizon"],
            "likely_unsold_value": sm["expiring_likely_unsold_value"],
            "top": [{"item_name": name, "batch_no": a.payload.get("batch_no"),
                     "days_left": a.payload.get("days_left"), "value_at_risk": _money(a.value_at_risk),
                     "likely_unsold_value": _money(a.likely_unsold_value)} for a, name in _top("expiry")],
        }
    elif q == "order":
        groups = _groups()
        data = {
            "items_below_minimum": sum(l["reason"] == "shortage" for g in groups for l in g["lines"]),
            "suppliers": [{"supplier_name": g["supplier_name"], "lines": len(g["lines"]),
                           # order totals are a pharmacist matter: the cashier sees counts only
                           **({"est_total": g["est_total"]} if user.role != "cashier" else {})} for g in groups],
        }
    elif q == "sales_today":
        with get_session_factory()() as s:
            ov = overview_for(s, user.role)
        data = {k: ov[k] for k in ("today", "same_day_last_week", "change_pct")}
    else:
        sm = summary()
        data = {
            "items": sm["dead_stock"]["items"], "value": sm["dead_stock"]["value"],
            "top": [{"item_name": name, "value_at_risk": _money(a.value_at_risk),
                     "last_sold_at": a.payload.get("last_sold_at")} for a, name in _top("dead_stock")],
        }
    return {"q": q, "data": data}


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[ChatTurn] = []


def _usage_today(username: str) -> tuple[int, int]:
    """(questions, tokens) this user has used since local midnight. Refused and failed questions count too."""
    from datetime import datetime, time

    from sqlalchemy import func

    from app.models import AssistantRun

    start = datetime.combine(datetime.now().date(), time.min).astimezone()
    with get_session_factory()() as s:
        n, tok = s.execute(select(func.count(AssistantRun.id),
                                  func.coalesce(func.sum(func.coalesce(AssistantRun.input_tokens, 0)
                                                         + func.coalesce(AssistantRun.output_tokens, 0)), 0))
                           .where(AssistantRun.username == username, AssistantRun.asked_at >= start,
                                  AssistantRun.status != "blocked")).one()
    return int(n), int(tok)


@router.post("/assistant/chat")
def chat(body: ChatIn, user: CurrentUser = Depends(require("pharmacist"))) -> dict:
    """Free-text question (Arabic or English). Off unless AI_ENABLED=true. Uses only the fixed read-only tools."""
    from app.assistant.chat import AssistantError, ask, record, tokens_this_month
    from app.config import settings

    if not settings.ai_enabled:
        raise HTTPException(503, "The free-text assistant is switched off.")
    refuse("ai_assistant")
    from app import appsettings

    with get_session_factory()() as s:
        caps = appsettings.read_settings(s)
    questions, tokens = _usage_today(user.username)
    max_q, max_t = caps["assistant_daily_questions"], caps["assistant_daily_tokens"]
    budget = caps["assistant_monthly_tokens"]
    left = None if budget is None else budget - tokens_this_month()

    def block(message: str) -> HTTPException:
        record(user, body.question, "blocked", error=message)
        return HTTPException(429, message)

    if left is not None and left <= 0:
        raise block("Monthly limit reached: the pharmacy has used its assistant allowance for this month. An owner can change it.")
    if max_q and questions >= max_q:
        raise block(f"Daily limit reached: {max_q} questions per person per day. Try again tomorrow.")
    if max_t and tokens >= max_t:
        raise block("Daily limit reached: the assistant has used its allowance for today. Try again tomorrow.")
    try:
        return ask(body.question, [t.model_dump() for t in body.history], user, left)
    except AssistantError as exc:
        raise HTTPException(502, str(exc))
