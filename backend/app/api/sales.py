from app.auth import CurrentUser, require
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session

from app import appsettings
from app.db import get_session_factory
from app.features import enabled, require_feature
from app.models import SaleLine, Shift

router = APIRouter()
CENT = Decimal("0.01")


def money(value) -> Decimal:
    return Decimal(value or 0).quantize(CENT)


def day_stats(session: Session, day: date) -> tuple[Decimal, int, int]:
    """(total, lines, invoices) for one day. total = sum(quantity x unit price); returns are negative."""
    start = datetime.combine(day, time.min)
    total, lines, invoices = session.execute(
        select(
            func.coalesce(func.sum(SaleLine.quantity * SaleLine.unit_price), 0),
            func.count(SaleLine.id),
            func.count(func.distinct(SaleLine.invoice_no)),
        ).where(SaleLine.sold_at >= start, SaleLine.sold_at < start + timedelta(days=1))
    ).one()
    return money(total), lines, invoices


def change_pct(today_total: Decimal, last_total: Decimal) -> float | None:
    if last_total == 0:
        return None
    return round(float((today_total - last_total) / last_total * 100), 1)


def build_overview(session: Session, today: date | None = None) -> dict:
    today = today or date.today()
    total, lines, invoices = day_stats(session, today)
    last_day = today - timedelta(days=7)
    last_total, _, _ = day_stats(session, last_day)

    first = today - timedelta(days=13)
    day_col = cast(SaleLine.sold_at, Date)
    by_day = {
        d: money(t)
        for d, t in session.execute(
            select(day_col, func.sum(SaleLine.quantity * SaleLine.unit_price))
            .where(SaleLine.sold_at >= datetime.combine(first, time.min),
                   SaleLine.sold_at < datetime.combine(today + timedelta(days=1), time.min))
            .group_by(day_col)
        )
    }
    series = [{"date": (first + timedelta(days=i)).isoformat(),
               "total": str(by_day.get(first + timedelta(days=i), money(0)))} for i in range(14)]

    cfg = appsettings.read_settings(session)
    target = appsettings.parse_target(cfg["daily_target"])
    target_pct = round(float(total / target * 100), 1) if target else None
    return {
        "today": {"date": today.isoformat(), "total": str(total), "lines": lines, "invoices": invoices},
        "same_day_last_week": {"date": last_day.isoformat(), "total": str(last_total)},
        "change_pct": change_pct(total, last_total),
        "series": series,
        "daily_target": str(target) if target is not None else None,
        "target_pct": target_pct,
        "currency": cfg["currency"],
    }


def hidden_from(session: Session, role: str) -> date | None:
    """First day whose sales are kept from this user: a cashier must not see the sales of an open shift. Together
    with the opening float they would give away the cash the blind count is meant to check."""
    if role != "cashier" or not enabled("closing", session):
        return None
    opened = session.scalar(select(Shift.opened_at).where(Shift.status == "open"))
    return opened.date() if opened else None


def overview_for(session: Session, role: str) -> dict:
    out = build_overview(session)
    hidden = hidden_from(session, role)
    if hidden is not None:
        out["today"] = {"date": out["today"]["date"], "total": None, "lines": None, "invoices": None}
        out["change_pct"] = out["target_pct"] = None
        for point in out["series"]:  # a shift can run past midnight
            if point["date"] >= hidden.isoformat():
                point["total"] = None
        out["hidden"] = "open_shift"
    return out


@router.get("/sales/overview", dependencies=[require_feature("sales")])
def sales_overview(user: CurrentUser = Depends(require("cashier"))) -> dict:
    """Sales today versus the same weekday last week, the last 14 days, and progress to the daily target."""
    with get_session_factory()() as s:
        return overview_for(s, user.role)
