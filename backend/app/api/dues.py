"""Supplier dues: what we owe each supplier and what is overdue.

Invoices are typed in, or created from a synced purchase (purchase_no). Payments are recorded here.
Nothing is written to the legacy database."""
from fastapi import Depends
from app.auth import CurrentUser, Pharmacist, log_activity, require
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.db import get_session_factory
from app.events import bus
from app.features import require_feature
from app.finance.money import q, supplier_dues
from app.models import PurchaseLine, Supplier, SupplierInvoice, SupplierPayment

router = APIRouter(dependencies=[Pharmacist, require_feature("dues")])


class InvoiceIn(BaseModel):
    supplier_source_id: str
    amount: Decimal = Field(gt=0)
    invoice_no: str | None = None
    invoice_date: date | None = None
    due_date: date | None = None
    purchase_no: str | None = None
    note: str | None = None
    actor: str | None = None


class PaymentIn(BaseModel):
    supplier_source_id: str
    amount: Decimal = Field(gt=0)
    paid_date: date | None = None
    note: str | None = None
    actor: str | None = None


@router.get("/dues/suppliers")
def suppliers() -> dict:
    today = date.today()
    with get_session_factory()() as s:
        names = {x.source_id: x.name for x in s.scalars(select(Supplier))}
        inv = defaultdict(list)
        for i in s.scalars(select(SupplierInvoice).where(SupplierInvoice.voided_at.is_(None))):
            inv[i.supplier_source_id].append((i.amount, i.due_date, i.invoice_date))
        pay = defaultdict(list)
        for p in s.scalars(select(SupplierPayment).where(SupplierPayment.voided_at.is_(None))):
            pay[p.supplier_source_id].append(p.amount)
    rows = []
    for sid in sorted(set(inv) | set(pay)):
        d = supplier_dues(inv[sid], pay[sid], today)
        rows.append({"supplier_source_id": sid, "supplier_name": names.get(sid, sid), "due": str(d.due),
                     "overdue": str(d.overdue), "credit_left": str(d.credit_left),
                     "next_due": d.next_due.isoformat() if d.next_due else None})
    rows.sort(key=lambda r: (Decimal(r["overdue"]), Decimal(r["due"])), reverse=True)
    return {"total_due": str(q(sum((Decimal(r["due"]) for r in rows), Decimal(0)))),
            "total_overdue": str(q(sum((Decimal(r["overdue"]) for r in rows), Decimal(0)))),
            "suppliers": rows}


@router.get("/dues/suppliers/{supplier_source_id}")
def supplier(supplier_source_id: str) -> dict:
    with get_session_factory()() as s:
        inv = list(s.scalars(select(SupplierInvoice).where(SupplierInvoice.supplier_source_id == supplier_source_id)
                             .order_by(SupplierInvoice.invoice_date.desc(), SupplierInvoice.id.desc())))
        pay = list(s.scalars(select(SupplierPayment).where(SupplierPayment.supplier_source_id == supplier_source_id)
                             .order_by(SupplierPayment.paid_date.desc(), SupplierPayment.id.desc())))
        sup = s.scalars(select(Supplier).where(Supplier.source_id == supplier_source_id)).first()
    if not inv and not pay and sup is None:
        raise HTTPException(404, "supplier not found")
    d = supplier_dues([(i.amount, i.due_date, i.invoice_date) for i in inv if i.voided_at is None],
                      [p.amount for p in pay if p.voided_at is None], date.today())
    return {"supplier_source_id": supplier_source_id, "supplier_name": sup.name if sup else supplier_source_id,
            "due": str(d.due), "overdue": str(d.overdue), "credit_left": str(d.credit_left),
            "invoices": [{"id": i.id, "invoice_no": i.invoice_no, "invoice_date": i.invoice_date.isoformat(),
                          "due_date": i.due_date.isoformat() if i.due_date else None, "amount": str(i.amount),
                          "purchase_no": i.purchase_no, "voided": i.voided_at is not None} for i in inv],
            "payments": [{"id": p.id, "paid_date": p.paid_date.isoformat(), "amount": str(p.amount),
                          "note": p.note, "voided": p.voided_at is not None} for p in pay]}


@router.get("/dues/purchases")
def unbilled_purchases() -> list[dict]:
    """Synced purchases that have not been turned into an invoice yet, with their cost total."""
    with get_session_factory()() as s:
        billed = set(s.execute(select(SupplierInvoice.supplier_source_id, SupplierInvoice.purchase_no).where(
            SupplierInvoice.purchase_no.is_not(None), SupplierInvoice.voided_at.is_(None))).all())
        names = {x.source_id: x.name for x in s.scalars(select(Supplier))}
        rows = s.execute(select(
            PurchaseLine.purchase_no, PurchaseLine.supplier_source_id, func.min(PurchaseLine.purchased_at),
            func.sum(PurchaseLine.quantity * PurchaseLine.unit_cost),
        ).group_by(PurchaseLine.purchase_no, PurchaseLine.supplier_source_id)
         .order_by(func.min(PurchaseLine.purchased_at).desc()).limit(200)).all()
    return [{"purchase_no": n, "supplier_source_id": sid, "supplier_name": names.get(sid, sid),
             "purchased_on": at.date().isoformat(), "total": str(q(t or 0))}
            for n, sid, at, t in rows if (sid, n) not in billed]


@router.post("/dues/invoices", status_code=201)
def add_invoice(body: InvoiceIn, user: CurrentUser = Depends(require("pharmacist"))) -> dict:
    with get_session_factory()() as s:
        inv = SupplierInvoice(supplier_source_id=body.supplier_source_id, amount=q(body.amount),
                              invoice_no=body.invoice_no, invoice_date=body.invoice_date or date.today(),
                              due_date=body.due_date, purchase_no=body.purchase_no, note=body.note, actor=user.username)
        s.add(inv)
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            raise HTTPException(409, "that supplier purchase already has an invoice")
        iid = inv.id
    log_activity(user, "supplier_invoice", body.supplier_source_id, {"amount": str(body.amount)})
    bus.publish("dues", {"supplier_source_id": body.supplier_source_id})
    return {"id": iid}


@router.post("/dues/payments", status_code=201)
def add_payment(body: PaymentIn, user: CurrentUser = Depends(require("pharmacist"))) -> dict:
    with get_session_factory()() as s:
        p = SupplierPayment(supplier_source_id=body.supplier_source_id, amount=q(body.amount),
                            paid_date=body.paid_date or date.today(), note=body.note, actor=user.username)
        s.add(p)
        s.commit()
        pid = p.id
    log_activity(user, "supplier_payment", body.supplier_source_id, {"amount": str(body.amount)})
    bus.publish("dues", {"supplier_source_id": body.supplier_source_id})
    return {"id": pid}


@router.post("/dues/invoices/{invoice_id}/void")
def void_invoice(invoice_id: int, user: CurrentUser = Depends(require("owner"))) -> dict:
    log_activity(user, "supplier_invoice_voided", str(invoice_id))
    return _void(SupplierInvoice, invoice_id)


@router.post("/dues/payments/{payment_id}/void")
def void_payment(payment_id: int, user: CurrentUser = Depends(require("owner"))) -> dict:
    log_activity(user, "supplier_payment_voided", str(payment_id))
    return _void(SupplierPayment, payment_id)


def _void(model, row_id: int) -> dict:
    with get_session_factory()() as s:
        r = s.get(model, row_id)
        if r is None:
            raise HTTPException(404, "not found")
        if r.voided_at is None:
            r.voided_at = datetime.now(timezone.utc)
            s.commit()
    bus.publish("dues", {})
    return {"id": row_id, "voided": True}
