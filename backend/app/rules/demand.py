"""Demand shared by the rules and screens: sales pace per item, and how it is spread over batches.

Assumption, shown to staff: the earliest-expiring batch is sold first. Expired stock is never sold."""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from fractions import Fraction

from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session

from app.models import SaleLine
from app.rules.common import daily_rate, units_sold

UNKNOWN = None
MIN_HISTORY_DAYS = 7  # less sales history than this says nothing about the pace


@dataclass
class Demand:
    """Sales pace over the last `days` full days. `days` is shorter than the window when history is short."""
    days: int | None  # None: not enough sales history, every rate is unknown
    units: dict[str, int]

    def rate(self, item_source_id: str) -> Fraction | None:
        if self.days is None:
            return UNKNOWN
        return daily_rate(self.units.get(item_source_id, 0), self.days)


def rate_text(rate: Fraction) -> str:
    return str((Decimal(rate.numerator) / rate.denominator).quantize(Decimal("0.001")))


def read_demand(session: Session, as_of: date, window: int) -> Demand:
    first = session.scalar(select(func.min(SaleLine.sold_at)).where(
        SaleLine.sold_at < datetime.combine(as_of, time.min)))
    history = (as_of - first.date()).days if first else 0
    if history < MIN_HISTORY_DAYS:
        return Demand(None, {})
    days = min(window, history)
    return Demand(days, units_sold(session, as_of, days))


def unsold_by_batch(batches: list[tuple[str, int, int]], rate: Fraction | None) -> dict[str, int | None]:
    """batches: (key, quantity, days left) of ONE item. Returns units likely unsold at each batch's expiry.

    Up to its expiry date a batch can sell floor(rate x days left) units, minus what earlier batches
    already take, so the item's demand is never used twice."""
    out: dict[str, int | None] = {}
    taken = 0
    for key, quantity, days_left in sorted(batches, key=lambda b: (b[2], b[0])):
        if days_left < 0:
            out[key] = quantity
        elif rate is UNKNOWN:
            out[key] = UNKNOWN
        else:
            sells = min(quantity, max(0, int(rate * days_left) - taken))
            taken += sells
            out[key] = quantity - sells
    return out


def days_of_cover(stock: int | None, rate: Fraction | None) -> int | None:
    """Whole days the stock lasts at the current pace. None when unknown or when nothing sells."""
    if stock is None or not rate:
        return None
    return int(max(stock, 0) / rate)


def backtest(session: Session, as_of: date, window: int = 30, ahead: int = 14, folds: int = 4) -> dict:
    """Walk back through past sales and compare two forecasts of the next `ahead` days per item:
    the `window`-day average the companion uses, and the naive "same as the last `ahead` days".
    Error = sum of absolute misses / units actually sold. Lower is better."""
    day = cast(SaleLine.sold_at, Date)
    sold: dict[str, dict[date, int]] = {}
    for item, d, units in session.execute(
            select(SaleLine.item_source_id, day, func.sum(SaleLine.quantity))
            .where(SaleLine.sold_at < datetime.combine(as_of, time.min)).group_by(SaleLine.item_source_id, day)):
        sold.setdefault(item, {})[d] = int(units)
    first = min((min(days) for days in sold.values()), default=None)

    def total(days: dict[date, int], end: date, length: int) -> int:
        start = end - timedelta(days=length)
        return max(0, sum(u for d, u in days.items() if start <= d < end))

    miss = {"average": Decimal(0), "naive": Decimal(0)}
    actual, used = 0, 0
    for fold in range(1, folds + 1):
        origin = as_of - timedelta(days=ahead * fold)
        if first is None or first > origin - timedelta(days=window):
            break
        used += 1
        for days in sold.values():
            real = total(days, origin + timedelta(days=ahead), ahead)
            actual += real
            miss["average"] += abs(Decimal(total(days, origin, window)) * ahead / window - real)
            miss["naive"] += abs(total(days, origin, ahead) - real)
    if not used or not actual:
        return {"available": False, "periods": used, "window_days": window, "ahead_days": ahead}
    average, naive = (round(float(miss[k] / actual) * 100, 1) for k in ("average", "naive"))
    return {"available": True, "periods": used, "window_days": window, "ahead_days": ahead,
            "average_error_pct": average, "naive_error_pct": naive, "better": "average" if average <= naive else "naive"}
