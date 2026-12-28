"""Shift closing with a blind cash count.

While a shift is open, no endpoint reveals the expected cash. It is computed when the cashier
submits the count, and then stored with the difference."""
from fastapi import Depends
from app.auth import Cashier, CurrentUser, Pharmacist, log_activity, require
from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.db import get_session_factory
from app.events import bus
from app.features import require_feature
from app.finance.money import cash_difference, expected_cash, q
from app.models import SaleLine, Shift
from app.reports.period import is_behind, last_read

router = APIRouter(dependencies=[require_feature("closing")])


def _out(s: Shift) -> dict:
    d = {"id": s.id, "status": s.status, "opened_at": s.opened_at.isoformat(), "opened_by": s.opened_by,
         "opening_float": str(s.opening_float)}
    if s.status == "closed":  # expected figures exist only after closing
        d.update(closed_at=s.closed_at.isoformat(), closed_by=s.closed_by, counted_cash=str(s.counted_cash),
                 non_cash_total=str(s.non_cash_total), sales_total=str(s.sales_total),
                 expected_cash=str(s.expected_cash), difference=str(s.difference), note=s.note,
                 sales_may_be_incomplete=is_behind(s.sales_data_until, s.closed_at))
    return d


class OpenIn(BaseModel):
    opening_float: Decimal = Field(default=Decimal(0), ge=0)
    actor: str | None = None


class CloseIn(BaseModel):
    counted_cash: Decimal = Field(ge=0)
    non_cash_total: Decimal = Field(default=Decimal(0), ge=0)
    note: str | None = None
    actor: str | None = None


@router.get("/shifts/current", dependencies=[Cashier])
def current() -> dict:
    with get_session_factory()() as s:
        sh = s.scalars(select(Shift).where(Shift.status == "open")).first()
        return {"shift": _out(sh) if sh else None}


@router.get("/shifts", dependencies=[Pharmacist])
def history(limit: int = 30) -> list[dict]:
    with get_session_factory()() as s:
        rows = s.scalars(select(Shift).where(Shift.status == "closed").order_by(Shift.closed_at.desc()).limit(min(limit, 200)))
        return [_out(x) for x in rows]


@router.post("/shifts/open", status_code=201)
def open_shift(body: OpenIn, user: CurrentUser = Depends(require("cashier"))) -> dict:
    with get_session_factory()() as s:
        sh = Shift(status="open", opened_at=datetime.now(), opened_by=user.username, opening_float=q(body.opening_float))
        s.add(sh)
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise HTTPException(409, "a shift is already open; close it first")
        out = _out(sh)
    log_activity(user, "shift_opened", str(out["id"]))
    bus.publish("shift", {"status": "open"})
    return out


@router.post("/shifts/{shift_id}/close")
def close_shift(shift_id: int, body: CloseIn, user: CurrentUser = Depends(require("cashier"))) -> dict:
    with get_session_factory()() as s:
        sh = s.get(Shift, shift_id, with_for_update=True)  # two closes at once: the second one is refused
        if sh is None:
            raise HTTPException(404, "shift not found")
        if sh.status != "open":
            raise HTTPException(409, "shift is already closed")
        now = datetime.now()
        sales = s.scalar(select(func.coalesce(func.sum(SaleLine.quantity * SaleLine.unit_price), 0)).where(
            SaleLine.sold_at >= sh.opened_at, SaleLine.sold_at < now))
        sales = q(sales)
        non_cash = q(body.non_cash_total)
        exp = expected_cash(sh.opening_float, sales, non_cash)
        sh.status, sh.closed_at, sh.closed_by, sh.note = "closed", now, user.username, body.note
        sh.counted_cash, sh.non_cash_total, sh.sales_total = q(body.counted_cash), non_cash, sales
        sh.expected_cash, sh.difference = exp, cash_difference(q(body.counted_cash), exp)
        sh.sales_data_until = last_read(s)
        s.commit()
        out = _out(sh)
    log_activity(user, "shift_closed", str(shift_id), {"difference": out["difference"]})
    bus.publish("shift", {"status": "closed"})
    return out
