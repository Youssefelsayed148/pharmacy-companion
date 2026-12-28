from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Batch, Item
from app.rules.common import Candidate, get_params, horizon_for
from app.rules.demand import read_demand, unsold_by_batch


def verdict(days_left: int, unsold: int | None) -> str:
    if days_left < 0:
        return "expired"
    if unsold is None:
        return "unknown"
    return "sells_in_time" if unsold == 0 else "likely_unsold"


def expiry_candidates(session: Session, as_of: date) -> list[Candidate]:
    demand = read_demand(session, as_of, get_params(session)["rate_window_days"])
    names = {i.source_id: i.name for i in session.scalars(select(Item))}
    by_item: dict[str, list[Batch]] = defaultdict(list)
    for b in session.scalars(select(Batch).where(Batch.quantity > 0)):
        by_item[b.item_source_id].append(b)
    out = []
    for sid, batches in by_item.items():
        rate = demand.rate(sid)
        # every batch competes for the item's demand, also those outside the alert window
        unsold_of = unsold_by_batch([(b.source_id, b.quantity, (b.expiry_date - as_of).days) for b in batches], rate)
        for b in batches:
            days_left = (b.expiry_date - as_of).days
            horizon = horizon_for(days_left)
            if horizon is None:
                continue
            unsold = unsold_of[b.source_id]
            known = b.unit_cost is not None
            out.append(Candidate(
                key=f"expiry:{b.source_id}",
                kind="expiry",
                item_source_id=sid,
                batch_source_id=b.source_id,
                horizon=horizon,
                value_at_risk=b.quantity * b.unit_cost if known else None,
                likely_unsold_value=unsold * b.unit_cost if known and unsold is not None else None,
                payload={
                    "item_name": names.get(sid, sid),
                    "batch_no": b.batch_no,
                    "expiry_date": b.expiry_date.isoformat(),
                    "days_left": days_left,
                    "quantity": b.quantity,
                    "unit_cost": str(b.unit_cost) if known else None,
                    "units_sold_in_window": demand.units.get(sid, 0) if demand.days else None,
                    "window_days": demand.days,
                    "daily_rate": str(rate.quantize(Decimal("0.001"))) if rate is not None else None,
                    "other_batches": len(batches) - 1,
                    "likely_unsold_units": unsold,
                    "verdict": verdict(days_left, unsold),
                },
            ))
    return out
