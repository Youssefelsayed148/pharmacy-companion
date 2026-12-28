from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Item, ItemRule, SupplierRule
from app.orders import last_costs, on_order
from app.rules.common import Candidate, get_params, order_quantity, reorder_quantity, stock_on_hand
from app.rules.demand import days_of_cover, rate_text, read_demand


def _order_candidates(session: Session, as_of: date, kind: str) -> list[Candidate]:
    """shortage: below the minimum. stockout_risk: still at or above it, but selling out before a delivery could
    arrive. An item is in one list only. Stock means units that can still be sold."""
    params = get_params(session)
    cover = params["cover_days"]
    leads = dict(session.execute(select(SupplierRule.supplier_source_id, SupplierRule.lead_time_days)
                                 .where(SupplierRule.lead_time_days.is_not(None))).all())
    coming = on_order(session, as_of, params["on_order_days"])
    demand = read_demand(session, as_of, params["rate_window_days"])
    # Latest known purchase cost per item, for an estimated order value.
    last_cost = last_costs(session)
    point = func.coalesce(ItemRule.reorder_point, Item.min_qty)
    rows = session.execute(
        select(Item, point, ItemRule)
        .outerjoin(ItemRule, ItemRule.item_source_id == Item.source_id)
        .where(point.is_not(None)))
    on_hand = stock_on_hand(session, as_of)
    out = []
    for item, minimum, rule in rows:
        if item.source_id not in on_hand:
            continue  # no stock row: unknown, not zero
        total, stock = on_hand[item.source_id]
        rate = demand.rate(item.source_id)
        lead = leads.get(item.supplier_source_id, params["lead_time_days"])
        expected = coming.get(item.source_id, 0)
        left = days_of_cover(stock, rate)
        below = stock < minimum
        if below != (kind == "shortage") or (not below and (left is None or left > lead)):
            continue
        needed = reorder_quantity(rate or 0, lead, cover, stock + expected, minimum)
        pack, smallest = (rule.pack_size, rule.min_order_qty) if rule else (None, None)
        qty = order_quantity(needed, pack, smallest)
        cost = last_cost.get(item.source_id)
        out.append(Candidate(
            key=f"{kind}:{item.source_id}",
            kind=kind,
            item_source_id=item.source_id,
            payload={
                "item_name": item.name,
                "supplier_source_id": item.supplier_source_id,
                "stock": stock,
                "expired_qty": total - stock,
                "min_qty": minimum,
                "reorder_point_set": bool(rule and rule.reorder_point is not None),
                "days_of_cover": left,
                "units_sold_in_window": demand.units.get(item.source_id, 0) if demand.days else None,
                "window_days": demand.days,
                "daily_rate": rate_text(rate) if rate is not None else None,
                "lead_time_days": lead,
                "cover_days": cover,
                "on_order_qty": expected,
                "needed_qty": needed,
                "pack_size": pack,
                "min_order_qty": smallest,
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
