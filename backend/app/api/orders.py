import csv
import io
from collections import defaultdict
from decimal import Decimal

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.alerts import _visible
from app.db import get_session_factory
from app.models import Alert, OrderDraft, Supplier

router = APIRouter()


def _groups(supplier_source_id: str | None = None) -> list[dict]:
    with get_session_factory()() as s:
        names = {x.source_id: x.name for x in s.scalars(select(Supplier))}
        grouped = defaultdict(list)
        for a in s.scalars(_visible(select(Alert).where(Alert.kind == "shortage")).order_by(Alert.id)):
            sup = a.payload.get("supplier_source_id")
            if supplier_source_id is None or sup == supplier_source_id:
                grouped[sup].append(a)
    out = []
    for sup, alerts in sorted(grouped.items(), key=lambda kv: str(kv[0])):
        lines = [{"alert_id": a.id, "item_source_id": a.item_source_id, **a.payload} for a in alerts]
        total = sum((Decimal(l["est_line_total"]) for l in lines if l["est_line_total"]), Decimal(0))
        out.append({
            "supplier_source_id": sup,
            "supplier_name": names.get(sup, "No supplier"),
            "est_total": str(total),
            "lines": lines,
        })
    return out


@router.get("/orders/suggestions")
def suggestions() -> list[dict]:
    """Draft orders from open shortage alerts, one group per supplier, with the numbers behind each line."""
    return _groups()


@router.get("/orders/export.csv")
def export_csv(supplier_source_id: str | None = None) -> Response:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["supplier", "item", "suggested_qty", "est_unit_cost", "est_line_total"])
    for g in _groups(supplier_source_id):
        for l in g["lines"]:
            w.writerow([g["supplier_name"], l["item_name"], l["suggested_qty"],
                        l["est_unit_cost"] or "", l["est_line_total"] or ""])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=order-suggestions.csv"})


class OrderLineIn(BaseModel):
    item_source_id: str
    item_name: str
    qty: int = Field(ge=0)
    est_unit_cost: str | None = None


class ApproveIn(BaseModel):
    supplier_source_id: str | None = None
    lines: list[OrderLineIn]
    actor: str | None = None


@router.post("/orders/approve")
def approve(body: ApproveIn) -> Response:
    """Record an approved order (the log of approvals and exports) and return it as CSV.
    Nothing is sent to the supplier. Lines with quantity 0 are skipped."""
    lines = [l for l in body.lines if l.qty > 0]
    if not lines:
        raise HTTPException(422, "no lines with a quantity above 0")
    with get_session_factory()() as s:
        supplier = s.scalars(select(Supplier).where(Supplier.source_id == body.supplier_source_id)).first()
        supplier_name = supplier.name if supplier else ""
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["supplier", "item", "qty", "est_unit_cost", "est_line_total"])
        total = Decimal(0)
        stored = []
        for l in lines:
            cost = Decimal(l.est_unit_cost) if l.est_unit_cost else None
            line_total = l.qty * cost if cost is not None else None
            if line_total is not None:
                total += line_total
            w.writerow([supplier_name, l.item_name, l.qty, l.est_unit_cost or "",
                        str(line_total.quantize(Decimal("0.01"))) if line_total is not None else ""])
            stored.append({"item_source_id": l.item_source_id, "item_name": l.item_name, "qty": l.qty,
                           "est_unit_cost": l.est_unit_cost,
                           "est_line_total": str(line_total.quantize(Decimal("0.01"))) if line_total is not None else None})
        draft = OrderDraft(supplier_source_id=body.supplier_source_id, lines=stored,
                           total=total.quantize(Decimal("0.01")), status="approved", actor=body.actor,
                           approved_at=datetime.now(timezone.utc))
        s.add(draft)
        s.commit()
        draft_id = draft.id
    return Response(buf.getvalue(), media_type="text/csv", headers={
        "Content-Disposition": "attachment; filename=order.csv", "X-Order-Draft-Id": str(draft_id)})
