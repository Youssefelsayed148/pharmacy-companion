from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Item, PurchaseLine, StockLevel
from app.rules.common import Candidate, daily_rate, get_params, reorder_quantity, units_sold


def shortage_candidates(session: Session, as_of: date) -> list[Candidate]:
    params = get_params(session)
    window, lead, cover = params["rate_window_days"], params["lead_time_days"], params["cover_days"]
    sold = units_sold(session, as_of, window)
    # Latest purchase cost per item, for an estimated order value.
    last_cost: dict[str, object] = {}
    for p in session.scalars(select(PurchaseLine).order_by(PurchaseLine.purchased_at, PurchaseLine.id)):
        last_cost[p.item_source_id] = p.unit_cost
    out = []
    rows = session.execute(
        select(Item, StockLevel.quantity)
        .join(StockLevel, StockLevel.item_source_id == Item.source_id)
        .where(StockLevel.quantity < Item.min_qty)
    )
    for item, stock in rows:
        units = sold.get(item.source_id, 0)
        rate = daily_rate(units, window)
        qty = reorder_quantity(rate, lead, cover, stock, item.min_qty)
        cost = last_cost.get(item.source_id)
        out.append(Candidate(
            key=f"shortage:{item.source_id}",
            kind="shortage",
            item_source_id=item.source_id,
            payload={
                "item_name": item.name,
                "supplier_source_id": item.supplier_source_id,
                "stock": stock,
                "min_qty": item.min_qty,
                "units_sold_in_window": units,
                "window_days": window,
                "daily_rate": str(rate.quantize(Decimal("0.001"))),
                "lead_time_days": lead,
                "cover_days": cover,
                "suggested_qty": qty,
                "est_unit_cost": str(cost) if cost is not None else None,
                "est_line_total": str(qty * cost) if cost is not None else None,
            },
        ))
    return out
