"""Shared pieces for the rules. Money logic is in small pure functions so it can be checked by hand."""
import math
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import SaleLine, Setting

# Placeholder defaults. The owner confirms real values; they are stored in the settings table.
DEFAULTS = {
    "rate_window_days": 30,
    "dead_stock_days": 90,
    "lead_time_days": 3,
    "cover_days": 14,
    "overstock_days": 120,
    "on_order_days": 30,  # an approved order older than this no longer counts as on its way
}


def get_params(session: Session) -> dict:
    params = dict(DEFAULTS)
    for row in session.scalars(select(Setting)):
        if row.key in DEFAULTS:
            params[row.key] = row.value
    return params


@dataclass
class Candidate:
    key: str
    kind: str
    item_source_id: str
    horizon: int | None = None
    batch_source_id: str | None = None
    value_at_risk: Decimal | None = None
    likely_unsold_value: Decimal | None = None
    payload: dict = field(default_factory=dict)


def sales_window(as_of: date, days: int) -> tuple[datetime, datetime]:
    """The `days` full days before `as_of` (today's partial day is not counted)."""
    return datetime.combine(as_of - timedelta(days=days), time.min), datetime.combine(as_of, time.min)


def units_sold(session: Session, as_of: date, days: int) -> dict[str, int]:
    """Net units sold per item in the window (returns are negative and reduce it)."""
    start, end = sales_window(as_of, days)
    rows = session.execute(
        select(SaleLine.item_source_id, func.sum(SaleLine.quantity))
        .where(SaleLine.sold_at >= start, SaleLine.sold_at < end)
        .group_by(SaleLine.item_source_id)
    )
    return {item: int(total) for item, total in rows}


def daily_rate(units: int, days: int) -> Decimal:
    return Decimal(max(units, 0)) / Decimal(days)


def ceil_units(value: Decimal) -> int:
    return math.ceil(value)


def horizon_for(days_left: int) -> int | None:
    """0 = already expired, else the tightest of 30, 60, 90 days; None if later than 90."""
    if days_left < 0:
        return 0
    for horizon in (30, 60, 90):
        if days_left <= horizon:
            return horizon
    return None


def likely_unsold(quantity: int, rate: Decimal, days_left: int) -> int:
    """SPEC 7: max(0, ceil(quantity - daily rate x days left))."""
    return max(0, ceil_units(Decimal(quantity) - rate * max(days_left, 0)))


def reorder_quantity(rate: Decimal, lead_time_days: int, cover_days: int, stock: int, min_qty: int) -> int:
    """Cover lead time plus cover days of sales, minus stock; never less than what restores the minimum."""
    target = ceil_units(rate * (lead_time_days + cover_days))
    return max(0, target - stock, min_qty - stock)


def order_quantity(needed: int, pack_size: int | None, min_order_qty: int | None) -> int:
    """At least the smallest order, rounded up to whole packs. Nothing needed stays nothing."""
    if needed <= 0:
        return 0
    qty = max(needed, min_order_qty or 0)
    return math.ceil(qty / pack_size) * pack_size if pack_size else qty
