from app.auth import Cashier
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import Date, cast, func, select

from app.api.sales import CENT, money
from app.db import get_session_factory
from app.features import enabled_alert_kinds, states
from app.models import Alert, Batch, Item, SaleLine, StockLevel, Supplier
from app.rules.common import daily_rate, get_params, likely_unsold, units_sold

router = APIRouter()


def _health(stock: int | None, min_qty: int | None) -> str:
    if stock is None:
        return "unknown"  # no stock row in the source: not the same as out of stock
    if stock <= 0:
        return "out"
    return "low" if min_qty is not None and stock < min_qty else "ok"


@router.get("/stock", dependencies=[Cashier])
def stock_list(
    tab: Literal["all", "low", "expiring", "dead"] = "all",
    q: str = "",
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> dict:
    """Items with stock, health, 30-day sales and money value, for the Stock screen tabs."""
    today = date.today()
    with get_session_factory()() as s:
        window = get_params(s)["rate_window_days"]
        sold = units_sold(s, today, window)
        suppliers = {x.source_id: x.name for x in s.scalars(select(Supplier))}
        stock = {r[0]: int(r[1]) for r in s.execute(
            select(StockLevel.item_source_id, func.sum(StockLevel.quantity)).group_by(StockLevel.item_source_id))}
        value = {r[0]: Decimal(r[1]) for r in s.execute(
            select(Batch.item_source_id, func.sum(Batch.quantity * Batch.unit_cost))
            .where(Batch.quantity > 0).group_by(Batch.item_source_id))
            if r[1] is not None}
        unknown_cost = set(s.scalars(select(Batch.item_source_id).where(
            Batch.quantity > 0, Batch.unit_cost.is_(None))))
        st = states(s)
        if (tab == "expiring" and not st["expiry"]["enabled"]) or (tab == "dead" and not st["dead_stock"]["enabled"]):
            raise HTTPException(404, "that feature is switched off")
        expiring = set(s.scalars(select(Alert.item_source_id).where(
            Alert.kind == "expiry", Alert.status != "resolved").distinct()))
        dead = set(s.scalars(select(Alert.item_source_id).where(
            Alert.kind == "dead_stock", Alert.status == "open")))
        query = select(Item)
        if q.strip():
            query = query.where(Item.name.ilike(f"%{q.strip()}%"))
        rows = []
        for item in s.scalars(query):
            sid = item.source_id
            qty = stock.get(sid)
            rows.append({
                "item_source_id": sid, "name": item.name,
                "supplier_name": suppliers.get(item.supplier_source_id),
                "stock": qty, "min_qty": item.min_qty, "health": _health(qty, item.min_qty),
                "units_30d": sold.get(sid, 0) if st["sales"]["enabled"] else None,
                "value": None if sid in unknown_cost or not st["expiry"]["enabled"] else str(money(value.get(sid, 0))),
                "has_expiry_alert": st["expiry"]["enabled"] and sid in expiring,
                "is_dead": st["dead_stock"]["enabled"] and sid in dead,
            })
    if tab == "low":
        rows = [r for r in rows if r["health"] in ("out", "low")]
        rows.sort(key=lambda r: (r["health"] != "out", r["name"]))
    else:
        if tab == "expiring":
            rows = [r for r in rows if r["has_expiry_alert"]]
        elif tab == "dead":
            rows = [r for r in rows if r["is_dead"]]
        rows.sort(key=lambda r: (r["value"] is None, -Decimal(r["value"] or 0), r["name"]))
    return {"total": len(rows), "items": rows[offset: offset + limit]}


@router.get("/items/{item_source_id}", dependencies=[Cashier])
def item_detail(item_source_id: str) -> dict:
    """Everything the item drawer shows: stock, margin, 14-day sales, batches with verdicts, alerts."""
    today = date.today()
    with get_session_factory()() as s:
        item = s.scalars(select(Item).where(Item.source_id == item_source_id)).first()
        if item is None:
            raise HTTPException(404, "item not found")
        supplier = s.scalars(select(Supplier).where(Supplier.source_id == item.supplier_source_id)).first()
        total = s.scalar(select(func.sum(StockLevel.quantity)).where(StockLevel.item_source_id == item_source_id))
        stock = None if total is None else int(total)
        st = states(s)
        window = get_params(s)["rate_window_days"]
        units = units_sold(s, today, window).get(item_source_id, 0)
        rate = daily_rate(units, window)

        batches = list(s.scalars(select(Batch).where(
            Batch.item_source_id == item_source_id, Batch.quantity > 0).order_by(Batch.expiry_date, Batch.id)))
        total_qty = sum(b.quantity for b in batches)
        costed = total_qty and all(b.unit_cost is not None for b in batches)
        avg_cost = (sum(b.quantity * b.unit_cost for b in batches) / total_qty).quantize(CENT) if costed else None
        margin = None
        if avg_cost is not None and item.sell_price:
            margin = round(float((item.sell_price - avg_cost) / item.sell_price * 100), 1)

        first = today - timedelta(days=13)
        day_col = cast(SaleLine.sold_at, Date)
        per_day = dict(s.execute(
            select(day_col, func.sum(SaleLine.quantity)).where(
                SaleLine.item_source_id == item_source_id,
                SaleLine.sold_at >= first, SaleLine.sold_at < today + timedelta(days=1)).group_by(day_col)).all())
        sales_14d = [{"date": (first + timedelta(days=i)).isoformat(),
                      "units": int(per_day.get(first + timedelta(days=i), 0))} for i in range(14)]

        batch_rows = []
        for b in batches:
            days_left = (b.expiry_date - today).days
            unsold = likely_unsold(b.quantity, rate, days_left)
            batch_rows.append({
                "batch_source_id": b.source_id, "batch_no": b.batch_no,
                "expiry_date": b.expiry_date.isoformat(), "days_left": days_left,
                "quantity": b.quantity, "unit_cost": None if b.unit_cost is None else str(b.unit_cost),
                "value_at_risk": None if b.unit_cost is None else str(money(b.quantity * b.unit_cost)),
                "likely_unsold_units": unsold,
                "verdict": "sells_in_time" if unsold == 0 else "likely_unsold",
            })
        alerts = list(s.scalars(select(Alert).where(
            Alert.item_source_id == item_source_id, Alert.status != "resolved",
            Alert.kind.in_(enabled_alert_kinds(s))).order_by(Alert.id)))
        if not st["expiry"]["enabled"]:
            batch_rows = []
        suggested = next((a.payload.get("suggested_qty") for a in alerts
                          if a.kind == "shortage" and a.status == "open"), None)
        return {
            "item_source_id": item_source_id, "name": item.name,
            "supplier_name": supplier.name if supplier else None,
            "sell_price": None if item.sell_price is None else str(item.sell_price),
            "avg_cost": str(avg_cost) if avg_cost is not None else None,
            "margin_pct": margin, "stock": stock, "min_qty": item.min_qty,
            "units_30d": units, "daily_rate": str(rate.quantize(Decimal("0.001"))),
            "sales_14d": sales_14d, "batches": batch_rows,
            "alerts": [{"id": a.id, "kind": a.kind, "status": a.status, "horizon": a.horizon,
                        "value_at_risk": str(a.value_at_risk) if a.value_at_risk is not None else None}
                       for a in alerts],
            "suggested_order_qty": suggested,
        }
