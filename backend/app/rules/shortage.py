from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Item, ItemRule, PurchaseLine, StockLevel
from app.rules.common import Candidate, get_params, reorder_quantity
from app.rules.demand import days_of_cover, read_demand


def _order_candidates(session: Session, as_of: date, kind: str) -> list[Candidate]:
    """shortage: below the minimum. stockout_risk: still at or above it, but selling out before a delivery could
    arrive. An item is in one list only."""
    params = get_params(session)
    lead, cover = params["lead_time_days"], params["cover_days"]
    demand = read_demand(session, as_of, params["rate_window_days"])
    # Latest known purchase cost per item, for an estimated order value.
    last_cost = dict(session.execute(  # oldest first, so the latest purchase wins
        select(PurchaseLine.item_source_id, PurchaseLine.unit_cost)
        .order_by(PurchaseLine.purchased_at, PurchaseLine.id)).all())
    point = func.coalesce(ItemRule.reorder_point, Item.min_qty)
    rows = session.execute(
        select(Item, StockLevel.quantity, point, ItemRule)
        .join(StockLevel, StockLevel.item_source_id == Item.source_id)
        .outerjoin(ItemRule, ItemRule.item_source_id == Item.source_id)
        .where(point.is_not(None)))
    out = []
    for item, stock, minimum, rule in rows:
        rate = demand.rate(item.source_id)
        left = days_of_cover(stock, rate)
        below = stock < minimum
        if below != (kind == "shortage") or (not below and (left is None or left > lead)):
            continue
        qty = reorder_quantity(rate or Decimal(0), lead, cover, stock, minimum)
        cost = last_cost.get(item.source_id)
        out.append(Candidate(
            key=f"{kind}:{item.source_id}",
            kind=kind,
            item_source_id=item.source_id,
            payload={
                "item_name": item.name,
                "supplier_source_id": item.supplier_source_id,
                "stock": stock,
                "min_qty": minimum,
                "reorder_point_set": bool(rule and rule.reorder_point is not None),
                "days_of_cover": left,
                "units_sold_in_window": demand.units.get(item.source_id, 0) if demand.days else None,
                "window_days": demand.days,
                "daily_rate": str(rate.quantize(Decimal("0.001"))) if rate is not None else None,
                "lead_time_days": lead,
                "cover_days": cover,
                "suggested_qty": qty,
                "est_unit_cost": str(cost) if cost is not None else None,
                "est_line_total": str(qty * cost) if cost is not None else None,
            },
        ))
    return out


def shortage_candidates(session: Session, as_of: date) -> list[Candidate]:
    return _order_candidates(session, as_of, "shortage")


def stockout_candidates(session: Session, as_of: date) -> list[Candidate]:
    return _order_candidates(session, as_of, "stockout_risk")
