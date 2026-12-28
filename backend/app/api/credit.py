"""Customer credit: who owes what, and how old it is. Entered in the companion only."""
from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import Depends
from app.auth import CurrentUser, Pharmacist, log_activity, require
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db import get_session_factory
from app.events import bus
from app.features import require_feature
from app.finance.money import BUCKETS, credit_ageing, q
from app.models import CreditEntry, Customer

router = APIRouter(dependencies=[Pharmacist, require_feature("credit")])


class CustomerIn(BaseModel):
    name: str = Field(min_length=1)
    code: str | None = None
    phone: str | None = None


class EntryIn(BaseModel):
    kind: str = Field(pattern="^(charge|payment)$")
    amount: Decimal = Field(gt=0)
    entry_date: date | None = None
    note: str | None = None
    actor: str | None = None


def _entries(s, customer_id: int) -> list[CreditEntry]:
    return list(s.scalars(select(CreditEntry).where(CreditEntry.customer_id == customer_id)
                          .order_by(CreditEntry.entry_date, CreditEntry.id)))


def _summary(c: Customer, entries: list[CreditEntry], today: date) -> dict:
    live = [(e.kind, e.amount, e.entry_date) for e in entries if e.voided_at is None]
    a = credit_ageing(live, today)
    return {"id": c.id, "name": c.name, "code": c.code, "phone": c.phone, "balance": str(a.balance),
            "ageing": {b: str(a.buckets[b]) for b in BUCKETS},
            "oldest_open_charge": a.oldest_open_charge.isoformat() if a.oldest_open_charge else None}


@router.get("/credit/customers")
def customers() -> dict:
    today = date.today()
    with get_session_factory()() as s:
        by_cust: dict[int, list[CreditEntry]] = {}
        for e in s.scalars(select(CreditEntry)):
            by_cust.setdefault(e.customer_id, []).append(e)
        rows = [_summary(c, by_cust.get(c.id, []), today) for c in s.scalars(select(Customer).order_by(Customer.name))]
    rows.sort(key=lambda r: Decimal(r["balance"]), reverse=True)
    owed = sum((Decimal(r["balance"]) for r in rows if Decimal(r["balance"]) > 0), Decimal(0))
    ageing = {b: str(sum((Decimal(r["ageing"][b]) for r in rows), Decimal(0))) for b in BUCKETS}
    return {"total_owed": str(q(owed)), "ageing": ageing, "customers": rows}


@router.post("/credit/customers", status_code=201)
def create_customer(body: CustomerIn) -> dict:
    with get_session_factory()() as s:
        c = Customer(name=body.name.strip(), code=body.code or None, phone=body.phone)
        s.add(c)
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise HTTPException(409, "that customer code is already used")
        return _summary(c, [], date.today())


@router.get("/credit/customers/{customer_id}")
def customer(customer_id: int) -> dict:
    with get_session_factory()() as s:
        c = s.get(Customer, customer_id)
        if c is None:
            raise HTTPException(404, "customer not found")
        entries = _entries(s, c.id)
        return {**_summary(c, entries, date.today()), "entries": [
            {"id": e.id, "kind": e.kind, "amount": str(e.amount), "entry_date": e.entry_date.isoformat(),
             "note": e.note, "actor": e.actor, "voided": e.voided_at is not None} for e in reversed(entries)]}


@router.post("/credit/customers/{customer_id}/entries", status_code=201)
def add_entry(customer_id: int, body: EntryIn, user: CurrentUser = Depends(require("pharmacist"))) -> dict:
    with get_session_factory()() as s:
        if s.get(Customer, customer_id) is None:
            raise HTTPException(404, "customer not found")
        e = CreditEntry(customer_id=customer_id, kind=body.kind, amount=q(body.amount),
                        entry_date=body.entry_date or date.today(), note=body.note, actor=user.username)
        s.add(e)
        s.commit()
        eid = e.id
    log_activity(user, "credit_entry", str(customer_id), {"kind": body.kind, "amount": str(body.amount)})
    bus.publish("credit", {"customer_id": customer_id})
    return {"id": eid}


@router.post("/credit/entries/{entry_id}/void")
def void_entry(entry_id: int, user: CurrentUser = Depends(require("owner"))) -> dict:
    with get_session_factory()() as s:
        e = s.get(CreditEntry, entry_id)
        if e is None:
            raise HTTPException(404, "entry not found")
        if e.voided_at is None:
            e.voided_at = datetime.now(timezone.utc)
            s.commit()
        cid = e.customer_id
    log_activity(user, "credit_entry_voided", str(entry_id))
    bus.publish("credit", {"customer_id": cid})
    return {"id": entry_id, "voided": True}
