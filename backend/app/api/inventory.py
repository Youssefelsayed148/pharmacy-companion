"""Inventory planning: per-product rules, data quality and the forecast check."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from app.auth import CurrentUser, Pharmacist, log_activity, require
from app.db import get_session_factory
from app.features import states
from app.models import Batch, Item, ItemRule, SaleLine, StockLevel
from app.rules.common import get_params
from app.rules.demand import MIN_HISTORY_DAYS, backtest, read_demand

router = APIRouter()
SAMPLE = 20


class RuleIn(BaseModel):
    reorder_point: int | None = Field(default=None, ge=0, le=1_000_000)
    pack_size: int | None = Field(default=None, ge=1, le=100_000)
    min_order_qty: int | None = Field(default=None, ge=1, le=1_000_000)


def rule_dict(rule: ItemRule | None) -> dict:
    return {k: getattr(rule, k, None) for k in ("reorder_point", "pack_size", "min_order_qty")}


@router.put("/items/{item_source_id}/rule")
def put_rule(item_source_id: str, body: RuleIn, user: CurrentUser = Depends(require("pharmacist"))) -> dict:
    """Set the reorder point, pack size and minimum order for one item. null = use the source's minimum / no limit."""
    with get_session_factory()() as s:
        if s.scalar(select(Item.id).where(Item.source_id == item_source_id)) is None:
            raise HTTPException(404, "item not found")
        rule = s.get(ItemRule, item_source_id) or ItemRule(item_source_id=item_source_id)
        for key, value in body.model_dump().items():
            setattr(rule, key, value)
        rule.updated_by = user.username
        s.add(rule)
        s.commit()
    log_activity(user, "item_rule_changed", item_source_id, body.model_dump())
    from app.sync.service import run_rules

    run_rules(["shortage", "stockout_risk"])
    return body.model_dump()


@router.get("/inventory/quality", dependencies=[Pharmacist])
def quality() -> dict:
    """Problems in the source data that make figures unreliable. The fix belongs in the pharmacy system."""
    today = date.today()
    with get_session_factory()() as s:
        st = states(s)

        def group(query) -> dict:
            total = s.scalar(select(func.count()).select_from(query.subquery()))
            rows = s.execute(query.order_by(Item.name).limit(SAMPLE)).all()
            return {"count": total, "items": [{"item_source_id": r[0], "name": r[1]} for r in rows]}

        item = select(Item.source_id, Item.name)
        issues = {
            "negative_stock": group(item.join(StockLevel, StockLevel.item_source_id == Item.source_id)
                                    .where(StockLevel.quantity < 0)),
            "no_stock_record": group(item.where(Item.source_id.not_in(select(StockLevel.item_source_id)))),
        }
        if st["expiry"]["enabled"]:
            batch = item.join(Batch, Batch.item_source_id == Item.source_id).where(Batch.quantity > 0).distinct()
            per_item = (select(Batch.item_source_id, func.sum(Batch.quantity).label("q"))
                        .group_by(Batch.item_source_id).subquery())
            issues |= {
                "missing_cost": group(batch.where(or_(Batch.unit_cost.is_(None), Batch.unit_cost == 0))),
                "missing_batch_number": group(batch.where(or_(Batch.batch_no.is_(None), Batch.batch_no == ""))),
                "expired_still_in_stock": group(batch.where(Batch.expiry_date < today)),
                "batches_do_not_match_stock": group(
                    item.join(StockLevel, StockLevel.item_source_id == Item.source_id)
                    .join(per_item, per_item.c.item_source_id == Item.source_id)
                    .where(StockLevel.quantity != per_item.c.q)),
            }
        demand = read_demand(s, today, get_params(s)["rate_window_days"])
        history = s.scalar(select(func.min(SaleLine.sold_at)))
    return {"issues": issues, "sales_history": {
        "since": history.date().isoformat() if history else None, "enough": demand.days is not None,
        "needed_days": MIN_HISTORY_DAYS, "days_used": demand.days}}


@router.get("/inventory/forecast-check", dependencies=[Pharmacist])
def forecast_check() -> dict:
    """How far the sales-pace forecast missed in past periods, next to a naive baseline."""
    with get_session_factory()() as s:
        if not states(s)["sales"]["enabled"]:
            raise HTTPException(404, "the sales feature is switched off")
        return backtest(s, date.today(), get_params(s)["rate_window_days"])
