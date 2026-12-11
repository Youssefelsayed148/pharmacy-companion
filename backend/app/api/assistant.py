"""The assistant answers four fixed questions from database queries. No language model."""
from typing import Literal

from fastapi import APIRouter
from sqlalchemy import select

from app.api.alerts import _visible, summary
from app.api.orders import _groups
from app.api.sales import build_overview
from app.db import get_session_factory
from app.models import Alert, Item

router = APIRouter()


def _top(kind: str, n: int = 3) -> list[tuple[Alert, str]]:
    with get_session_factory()() as s:
        alerts = list(s.scalars(
            _visible(select(Alert).where(Alert.kind == kind))
            .order_by(Alert.value_at_risk.desc().nulls_last(), Alert.id).limit(n)))
        names = {i.source_id: i.name for i in s.scalars(
            select(Item).where(Item.source_id.in_([a.item_source_id for a in alerts])))}
        return [(a, names.get(a.item_source_id, a.item_source_id)) for a in alerts]


@router.get("/assistant/ask")
def ask(q: Literal["expiring", "order", "sales_today", "dead_stock"]) -> dict:
    if q == "expiring":
        sm = summary()
        data = {
            "by_horizon": sm["expiring_by_horizon"],
            "likely_unsold_value": sm["expiring_likely_unsold_value"],
            "top": [{"item_name": name, "batch_no": a.payload.get("batch_no"),
                     "days_left": a.payload.get("days_left"), "value_at_risk": str(a.value_at_risk),
                     "likely_unsold_value": str(a.likely_unsold_value)} for a, name in _top("expiry")],
        }
    elif q == "order":
        groups = _groups()
        data = {
            "items_below_minimum": sum(len(g["lines"]) for g in groups),
            "suppliers": [{"supplier_name": g["supplier_name"], "lines": len(g["lines"]),
                           "est_total": g["est_total"]} for g in groups],
        }
    elif q == "sales_today":
        with get_session_factory()() as s:
            ov = build_overview(s)
        data = {k: ov[k] for k in ("today", "same_day_last_week", "change_pct")}
    else:
        sm = summary()
        data = {
            "items": sm["dead_stock"]["items"], "value": sm["dead_stock"]["value"],
            "top": [{"item_name": name, "value_at_risk": str(a.value_at_risk),
                     "last_sold_at": a.payload.get("last_sold_at")} for a, name in _top("dead_stock")],
        }
    return {"q": q, "data": data}
