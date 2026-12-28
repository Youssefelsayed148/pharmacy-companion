from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Batch, Item, PurchaseLine, SaleLine
from app.rules.common import Candidate, get_params, history_covers, known_cost


def dead_stock_candidates(session: Session, as_of: date) -> list[Candidate]:
    days = get_params(session)["dead_stock_days"]
    if not history_covers(session, as_of, days):
        return []  # "not sold for 90 days" cannot be known from less than 90 days of sales
    start = datetime.combine(as_of - timedelta(days=days), time.min)

    money: dict[str, Decimal] = defaultdict(Decimal)
    units: dict[str, int] = defaultdict(int)
    unknown_cost: set[str] = set()
    for b in session.scalars(select(Batch).where(Batch.quantity > 0)):
        if known_cost(b) is None:
            unknown_cost.add(b.item_source_id)  # the item's value is unknown, not the sum of the rest
        else:
            money[b.item_source_id] += b.quantity * b.unit_cost
        units[b.item_source_id] += b.quantity

    sold_recently = set(session.scalars(
        select(SaleLine.item_source_id)
        .where(SaleLine.sold_at >= start, SaleLine.quantity > 0).distinct()
    ))
    last_sale = dict(session.execute(
        select(SaleLine.item_source_id, func.max(SaleLine.sold_at))
        .where(SaleLine.quantity > 0).group_by(SaleLine.item_source_id)
    ).all())
    first_purchase = dict(session.execute(
        select(PurchaseLine.item_source_id, func.min(PurchaseLine.purchased_at))
        .group_by(PurchaseLine.item_source_id)
    ).all())

    out = []
    for item in session.scalars(select(Item)):
        sid = item.source_id
        if sid not in units or sid in sold_recently:
            continue
        if sid in first_purchase and first_purchase[sid] >= start:
            continue  # newly stocked: not enough time to sell yet
        last = last_sale.get(sid)
        out.append(Candidate(
            key=f"dead_stock:{sid}",
            kind="dead_stock",
            item_source_id=sid,
            value_at_risk=None if sid in unknown_cost else money[sid],
            payload={
                "item_name": item.name,
                "quantity": units[sid],
                "window_days": days,
                "last_sold_at": last.isoformat() if last else None,
            },
        ))
    return out
