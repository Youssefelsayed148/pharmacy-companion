import csv
import io
import logging
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.alerts import _visible
from app.auth import CurrentUser, Pharmacist, log_activity, require
from app.db import get_session_factory
from app.features import enabled, require_feature, source_capabilities
from app.models import Alert, Item, OrderDraft, OrderEvent, PurchaseLine, Setting, Supplier, SupplierRule
from app.orders import last_costs, newest_purchase_id, on_order, open_lines, order_state, receipts
from app.rules.common import get_params

router = APIRouter(dependencies=[Pharmacist, require_feature("orders")])
log = logging.getLogger("orders")
ORDER_LOCK = 720_013  # one approval at a time, so two people cannot order the same thing at once
PRICE_DAYS = 180
CENT = Decimal("0.01")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _xlsx(header: list[str], rows: list[list], total_row: list | None = None) -> bytes:
    """One sheet; money and quantities are real numbers so Excel can add them up."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Order"
    ws.append(header)
    for r in rows:
        ws.append(r)
    if total_row:
        ws.append(total_row)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for col, width in zip("ABCDE", (28, 40, 14, 14, 14)):
        ws.column_dimensions[col].width = width
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _num(x):
    return Decimal(x) if x not in (None, "") else None


def _groups(supplier_source_id: str | None = None) -> list[dict]:
    with get_session_factory()() as s:
        names = {x.source_id: x.name for x in s.scalars(select(Supplier))}
        rules = {r.supplier_source_id: r for r in s.scalars(select(SupplierRule))}
        prices = _other_prices(s, names) if enabled("price_comparison", s) else {}
        budget = _budget(s)
        grouped = defaultdict(list)
        for a in s.scalars(_visible(select(Alert).where(Alert.kind.in_(["shortage", "stockout_risk"]))).order_by(Alert.id)):
            grouped[a.payload.get("supplier_source_id")].append(
                {"alert_id": a.id, "item_source_id": a.item_source_id, "reason": a.kind, **a.payload,
                 "other_prices": prices.get(a.item_source_id, [])})
    if budget["left"] is not None:  # the most urgent lines use the budget first
        left = Decimal(budget["left"])
        for line in sorted((l for ls in grouped.values() for l in ls), key=_urgency):
            cost = Decimal(line["est_line_total"] or 0)
            line["over_budget"] = cost > left
            left -= 0 if line["over_budget"] else cost
    out = []
    for sup, lines in sorted(grouped.items(), key=lambda kv: str(kv[0])):
        if supplier_source_id is not None and sup != supplier_source_id:
            continue
        total = sum((Decimal(l["est_line_total"]) for l in lines if l["est_line_total"]), Decimal(0))
        out.append({
            "supplier_source_id": sup,
            "supplier_name": names.get(sup, "No supplier"),
            "est_total": str(total),
            "lines_without_cost": sum(1 for l in lines if not l["est_line_total"]),  # not in est_total
            "rule": _supplier_rule(rules.get(sup)),
            "lines": sorted(lines, key=_urgency),
        })
    return out


def _urgency(line: dict) -> tuple:
    left = line.get("days_of_cover")
    return (line["stock"] > 0, left is None, left or 0, line["alert_id"])


def _supplier_rule(rule: SupplierRule | None) -> dict:
    value = rule.min_order_value if rule else None
    return {"lead_time_days": rule.lead_time_days if rule else None,
            "min_order_value": None if value is None else str(value)}


def _other_prices(s, names: dict[str, str]) -> dict[str, list[dict]]:
    """Latest price per supplier in the last months, for items bought from more than one supplier. Cheapest first."""
    latest: dict[str, dict[str, PurchaseLine]] = defaultdict(dict)
    for p in s.scalars(select(PurchaseLine).where(
            PurchaseLine.supplier_source_id.is_not(None), PurchaseLine.quantity > 0, PurchaseLine.unit_cost > 0,
            PurchaseLine.purchased_at >= datetime.combine(date.today() - timedelta(days=PRICE_DAYS), datetime.min.time()))
            .order_by(PurchaseLine.purchased_at, PurchaseLine.id)):
        latest[p.item_source_id][p.supplier_source_id] = p
    return {item: [{"supplier_source_id": sup, "supplier_name": names.get(sup, sup), "unit_cost": str(p.unit_cost),
                    "purchased_on": p.purchased_at.date().isoformat()}
                   for sup, p in sorted(by.items(), key=lambda kv: (kv[1].unit_cost, kv[0]))]
            for item, by in latest.items() if len(by) > 1}


def _budget(s) -> dict:
    """This month's purchasing budget: bought so far (from the source) plus orders still on their way."""
    row = s.get(Setting, "monthly_purchase_budget")
    today = date.today()
    bought = None
    if "purchase_line" in source_capabilities():
        bought = Decimal(s.scalar(select(func.coalesce(func.sum(PurchaseLine.quantity * PurchaseLine.unit_cost), 0)).where(
            PurchaseLine.purchased_at >= datetime(today.year, today.month, 1))))
    coming = open_lines(s, today, get_params(s)["on_order_days"])
    value = sum((left * Decimal(l["est_unit_cost"]) for l, left in coming if l["est_unit_cost"]), Decimal(0))
    left = None if row is None or bought is None else Decimal(row.value) - bought - value
    return {"budget": row.value if row else None, "bought": None if bought is None else str(bought.quantize(CENT)),
            "on_order": str(value.quantize(CENT)), "left": None if left is None else str(left.quantize(CENT)),
            "on_order_lines_without_cost": sum(1 for l, _ in coming if not l["est_unit_cost"])}


@router.get("/orders/suggestions")
def suggestions() -> list[dict]:
    """Draft orders, one group per supplier, most urgent line first, with the numbers behind each line."""
    return _groups()


@router.get("/orders/budget")
def budget() -> dict:
    with get_session_factory()() as s:
        return _budget(s)


class SupplierRuleIn(BaseModel):
    lead_time_days: int | None = Field(default=None, ge=0, le=365)
    min_order_value: Decimal | None = Field(default=None, ge=0, le=100_000_000, decimal_places=2)


@router.put("/orders/suppliers/{supplier_source_id}/rule")
def put_supplier_rule(supplier_source_id: str, body: SupplierRuleIn,
                      user: CurrentUser = Depends(require("pharmacist"))) -> dict:
    with get_session_factory()() as s:
        if s.scalar(select(Supplier.id).where(Supplier.source_id == supplier_source_id)) is None:
            raise HTTPException(404, "supplier not found")
        rule = s.get(SupplierRule, supplier_source_id) or SupplierRule(supplier_source_id=supplier_source_id)
        rule.lead_time_days, rule.min_order_value, rule.updated_by = body.lead_time_days, body.min_order_value, user.username
        s.add(rule)
        s.commit()
        out = _supplier_rule(rule)
    log_activity(user, "supplier_rule_changed", supplier_source_id, out)
    _refresh()
    return out


@router.get("/orders/export.csv")
def export_csv(supplier_source_id: str | None = None, user: CurrentUser = Depends(require("pharmacist"))) -> Response:
    log_activity(user, "order_suggestions_exported", supplier_source_id, {"format": "csv"})
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["supplier", "item", "suggested_qty", "est_unit_cost", "est_line_total"])
    for g in _groups(supplier_source_id):
        for l in (x for x in g["lines"] if x["suggested_qty"]):
            w.writerow([g["supplier_name"], l["item_name"], l["suggested_qty"],
                        l["est_unit_cost"] or "", l["est_line_total"] or ""])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=order-suggestions.csv"})


@router.get("/orders/export.xlsx")
def export_xlsx(supplier_source_id: str | None = None, user: CurrentUser = Depends(require("pharmacist"))) -> Response:
    log_activity(user, "order_suggestions_exported", supplier_source_id, {"format": "xlsx"})
    rows = [[g["supplier_name"], l["item_name"], l["suggested_qty"], _num(l["est_unit_cost"]), _num(l["est_line_total"])]
            for g in _groups(supplier_source_id) for l in g["lines"] if l["suggested_qty"]]
    return Response(_xlsx(["supplier", "item", "suggested_qty", "est_unit_cost", "est_line_total"], rows), media_type=XLSX,
                    headers={"Content-Disposition": "attachment; filename=order-suggestions.xlsx"})


class OrderLineIn(BaseModel):
    item_source_id: str
    qty: int = Field(ge=0, le=1_000_000)
    est_unit_cost: Decimal | None = None  # what the screen showed; refused when it is no longer the latest cost
    on_order_qty: int | None = None  # what the screen showed; refused when someone ordered it meanwhile


class ApproveIn(BaseModel):
    request_id: str = Field(min_length=8, max_length=64)
    supplier_source_id: str | None = None
    lines: list[OrderLineIn] = Field(max_length=2000)


def _refresh() -> None:
    """Work the suggestions out again. The change itself is already saved, so a failure here must not hide it."""
    from app.sync.service import run_rules
    try:
        run_rules(["shortage", "stockout_risk"])
    except Exception:  # logged in sync_run as well
        log.exception("suggestions were not refreshed")


def _order_file(s, order: OrderDraft, format: str) -> Response:
    supplier = s.scalar(select(Supplier.name).where(Supplier.source_id == order.supplier_source_id)) or ""
    header = ["supplier", "item", "qty", "est_unit_cost", "est_line_total"]
    headers = {"Content-Disposition": f"attachment; filename=order-{order.id}.{format}", "X-Order-Draft-Id": str(order.id)}
    if format == "xlsx":
        rows = [[supplier, l["item_name"], l["qty"], _num(l["est_unit_cost"]), _num(l["est_line_total"])] for l in order.lines]
        return Response(_xlsx(header, rows, ["", "Total", None, None, order.total]), media_type=XLSX, headers=headers)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    for l in order.lines:
        w.writerow([supplier, l["item_name"], l["qty"], l["est_unit_cost"] or "", l["est_line_total"] or ""])
    return Response(buf.getvalue(), media_type="text/csv", headers=headers)


def _check_format(format: str) -> None:
    if format not in ("csv", "xlsx"):
        raise HTTPException(422, "format must be csv or xlsx")


@router.post("/orders/approve")
def approve(body: ApproveIn, format: str = "csv", user: CurrentUser = Depends(require("pharmacist"))) -> Response:
    """Record an approved order and return it as CSV (default) or Excel (?format=xlsx). Nothing is sent to the supplier.
    Sending the same request_id again returns the same order. Lines with quantity 0 are skipped."""
    _check_format(format)
    lines = [l for l in body.lines if l.qty > 0]
    ids = {l.item_source_id for l in lines}
    if not lines or len(ids) != len(lines):
        raise HTTPException(422, "send at least one line with a quantity above 0, and each item once")
    with get_session_factory()() as s:
        s.execute(select(func.pg_advisory_xact_lock(ORDER_LOCK)))
        order = s.scalar(select(OrderDraft).where(OrderDraft.request_id == body.request_id))
        if order is not None:
            same = {l.item_source_id: l.qty for l in lines} == {l["item_source_id"]: l["qty"] for l in order.lines}
            if not same or order.supplier_source_id != body.supplier_source_id or order.actor != user.username:
                raise HTTPException(409, "this request was already used for another order")
            return _order_file(s, order, format)
        if body.supplier_source_id is not None and s.scalar(
                select(Supplier.id).where(Supplier.source_id == body.supplier_source_id)) is None:
            raise HTTPException(422, "unknown supplier")
        names = dict(s.execute(select(Item.source_id, Item.name).where(Item.source_id.in_(ids))).all())
        if ids - set(names):
            raise HTTPException(422, "unknown item")
        costs = last_costs(s, ids)
        coming = on_order(s, date.today(), get_params(s)["on_order_days"])
        if any(costs.get(l.item_source_id) != l.est_unit_cost for l in lines) or any(
                l.on_order_qty is not None and l.on_order_qty != coming.get(l.item_source_id, 0) for l in lines):
            raise HTTPException(409, "the suggestion changed: reload and check it again")
        suggested = {a.item_source_id: a.payload.get("suggested_qty") for a in s.scalars(select(Alert).where(
            Alert.kind.in_(["shortage", "stockout_risk"]), Alert.status == "open", Alert.item_source_id.in_(ids)))}
        stored, total = [], Decimal(0)
        for l in lines:
            cost = costs.get(l.item_source_id)
            value = None if cost is None else (l.qty * cost).quantize(CENT)
            total += value or 0
            stored.append({"item_source_id": l.item_source_id, "item_name": names[l.item_source_id], "qty": l.qty,
                           "suggested_qty": suggested.get(l.item_source_id),
                           "est_unit_cost": None if cost is None else str(cost),
                           "est_line_total": None if value is None else str(value)})
        order = OrderDraft(supplier_source_id=body.supplier_source_id, lines=stored, total=total, status="approved",
                           actor=user.username, approved_at=datetime.now(timezone.utc), request_id=body.request_id,
                           purchases_seen=newest_purchase_id(s))
        s.add(order)
        s.flush()
        s.add_all([OrderEvent(order_id=order.id, event="approved", actor=user.username, detail={
                       "changed_lines": sum(1 for l in stored if l["suggested_qty"] is not None and l["qty"] != l["suggested_qty"])}),
                   OrderEvent(order_id=order.id, event="exported", actor=user.username, detail={"format": format})])
        s.commit()
        response = _order_file(s, order, format)
        log_activity(user, "order_approved", body.supplier_source_id,
                     {"draft_id": order.id, "total": str(order.total), "format": format})
    _refresh()
    return response


@router.get("/orders")
def history(limit: int = Query(30, ge=1, le=200)) -> list[dict]:
    """Approved orders, newest first: what was suggested, ordered and received, and what happened to each."""
    today = date.today()
    with get_session_factory()() as s:
        names = {x.source_id: x.name for x in s.scalars(select(Supplier))}
        wait = get_params(s)["on_order_days"]
        got = receipts(s, wait)
        orders = list(s.scalars(select(OrderDraft).order_by(OrderDraft.id.desc()).limit(limit)))
        events = defaultdict(list)
        for e in s.scalars(select(OrderEvent).where(OrderEvent.order_id.in_([o.id for o in orders])).order_by(OrderEvent.id)):
            events[e.order_id].append({"event": e.event, "actor": e.actor, "at": e.created_at, "detail": e.detail})
        out = []
        for o in orders:
            mine = got.get(o.id)
            lines = []
            for l in o.lines:
                r = (mine or {}).get(l["item_source_id"])
                lines.append({**l, "received_qty": r["received"] if r else None,
                              "received_unit_cost": str((r["received_value"] / r["received"]).quantize(CENT))
                              if r and r["received"] else None})
            out.append({"id": o.id, "supplier_source_id": o.supplier_source_id,
                        "supplier_name": names.get(o.supplier_source_id), "total": str(o.total),
                        "state": order_state(o, mine, today, wait), "actor": o.actor, "approved_at": o.approved_at,
                        "lines": lines, "events": events[o.id]})
    return out


@router.get("/orders/{order_id}/export")
def export_order(order_id: int, format: str = "csv", user: CurrentUser = Depends(require("pharmacist"))) -> Response:
    """The file of an approved order again."""
    _check_format(format)
    with get_session_factory()() as s:
        order = s.get(OrderDraft, order_id)
        if order is None:
            raise HTTPException(404, "order not found")
        s.add(OrderEvent(order_id=order_id, event="exported", actor=user.username, detail={"format": format}))
        s.commit()
        return _order_file(s, order, format)


@router.post("/orders/{order_id}/{end}")
def end_order(order_id: int, end: Literal["cancel", "close"], user: CurrentUser = Depends(require("pharmacist"))) -> dict:
    """cancel: it was never ordered. close: nothing more will arrive. Either way the rest stops counting as on order.
    This only changes the companion's record: tell the supplier yourself."""
    status = {"cancel": "cancelled", "close": "closed"}[end]
    with get_session_factory()() as s:
        order = s.get(OrderDraft, order_id, with_for_update=True)
        if order is None:
            raise HTTPException(404, "order not found")
        if order.status == status:
            return {"id": order_id, "status": status}
        if order.status != "approved":
            raise HTTPException(409, f"the order is already {order.status}")
        if status == "cancelled" and any(r["received"] for r in
                                           receipts(s, get_params(s)["on_order_days"]).get(order_id, {}).values()):
            raise HTTPException(409, "part of it already arrived: close it instead")
        order.status, order.ended_at = status, datetime.now(timezone.utc)
        order.purchases_end = newest_purchase_id(s)  # later deliveries belong to other orders
        s.add(OrderEvent(order_id=order_id, event=status, actor=user.username))
        s.commit()
    log_activity(user, f"order_{status}", str(order_id), {})
    _refresh()
    return {"id": order_id, "status": status}
