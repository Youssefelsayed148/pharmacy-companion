import csv
import io
from collections import defaultdict
from decimal import Decimal

from fastapi import APIRouter
from fastapi.responses import Response
from sqlalchemy import select

from app.api.alerts import _visible
from app.db import get_session_factory
from app.models import Alert, Supplier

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
