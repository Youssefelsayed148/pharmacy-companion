from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Batch, Item, StockLevel
from app.rules.common import Candidate, ceil_units, get_params
from app.rules.demand import days_of_cover, read_demand


def overstock_candidates(session: Session, as_of: date) -> list[Candidate]:
    """Items that do sell but hold more than `overstock_days` of stock. Items that do not sell are dead stock."""
    params = get_params(session)
    demand = read_demand(session, as_of, params["rate_window_days"])
    limit = params["overstock_days"]
    cost: dict[str, tuple[Decimal, int] | None] = {}
    for b in session.scalars(select(Batch).where(Batch.quantity > 0)):
        so_far = cost.get(b.item_source_id, (Decimal(0), 0))
        cost[b.item_source_id] = None if so_far is None or b.unit_cost is None else (
            so_far[0] + b.quantity * b.unit_cost, so_far[1] + b.quantity)
    out = []
    for item, stock in session.execute(select(Item, StockLevel.quantity).join(
            StockLevel, StockLevel.item_source_id == Item.source_id).where(StockLevel.quantity > 0)):
        rate = demand.rate(item.source_id)
        if not rate:
            continue
        excess = stock - max(ceil_units(rate * limit), item.min_qty or 0)
        if excess <= 0:
            continue
        total = cost.get(item.source_id)
        average = total[0] / total[1] if total else None
        out.append(Candidate(
            key=f"overstock:{item.source_id}", kind="overstock", item_source_id=item.source_id,
            value_at_risk=None if average is None else (excess * average).quantize(Decimal("0.01")),
            payload={"item_name": item.name, "stock": stock, "excess_units": excess, "limit_days": limit,
                     "days_of_cover": days_of_cover(stock, rate), "daily_rate": str(rate.quantize(Decimal("0.001"))),
                     "window_days": demand.days}))
    return out
