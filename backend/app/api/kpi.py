from app.auth import Cashier
from datetime import date, timedelta

from fastapi import APIRouter
from sqlalchemy import select

from app.db import get_session_factory
from app.models import KpiSnapshot

router = APIRouter()
KEYS = ("expiring_value", "items_below_minimum", "dead_stock_value")


@router.get("/kpi/history", dependencies=[Cashier])
def kpi_history() -> dict:
    """Daily KPI values for the last 14 days, oldest first. Short or empty until history builds up."""
    first = date.today() - timedelta(days=13)
    out: dict[str, list] = {k: [] for k in KEYS}
    with get_session_factory()() as s:
        for row in s.scalars(select(KpiSnapshot).where(KpiSnapshot.day >= first).order_by(KpiSnapshot.day)):
            if row.key in out:
                out[row.key].append({"date": row.day.isoformat(), "value": str(row.value)})
    return out
