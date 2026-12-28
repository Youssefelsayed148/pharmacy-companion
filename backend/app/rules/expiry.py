from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Batch, Item
from app.rules.common import (
    Candidate, daily_rate, get_params, horizon_for, likely_unsold, units_sold,
)


def expiry_candidates(session: Session, as_of: date) -> list[Candidate]:
    params = get_params(session)
    window = params["rate_window_days"]
    sold = units_sold(session, as_of, window)
    names = {i.source_id: i.name for i in session.scalars(select(Item))}
    out = []
    for b in session.scalars(select(Batch).where(Batch.quantity > 0)):
        days_left = (b.expiry_date - as_of).days
        horizon = horizon_for(days_left)
        if horizon is None:
            continue
        units = sold.get(b.item_source_id, 0)
        rate = daily_rate(units, window)
        unsold = likely_unsold(b.quantity, rate, days_left)
        out.append(Candidate(
            key=f"expiry:{b.source_id}",
            kind="expiry",
            item_source_id=b.item_source_id,
            batch_source_id=b.source_id,
            horizon=horizon,
            value_at_risk=None if b.unit_cost is None else b.quantity * b.unit_cost,
            likely_unsold_value=None if b.unit_cost is None else unsold * b.unit_cost,
            payload={
                "item_name": names.get(b.item_source_id, b.item_source_id),
                "batch_no": b.batch_no,
                "expiry_date": b.expiry_date.isoformat(),
                "days_left": days_left,
                "quantity": b.quantity,
                "unit_cost": None if b.unit_cost is None else str(b.unit_cost),
                "units_sold_in_window": units,
                "window_days": window,
                "daily_rate": str(rate.quantize(Decimal("0.001"))),
                "likely_unsold_units": unsold,
                "verdict": "sells_in_time" if unsold == 0 else "likely_unsold",
            },
        ))
    return out
