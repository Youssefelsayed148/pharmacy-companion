"""The ONLY things the language model can do: call these fixed, read-only functions.

It cannot run SQL, cannot write anything, and customers are returned as totals only (no names)."""
import json
from datetime import date

from app.api.alerts import summary
from app.api.assistant import _money, _top
from app.api.credit import customers as credit_customers
from app.api.dues import suppliers as dues_suppliers
from app.api.orders import _groups
from app.api.sales import build_overview, day_stats
from app.api.search import search
from app.api.stock import item_detail
from app.db import get_session_factory
from app.features import states

MAX_RESULT_CHARS = 8000

DATE_PROP = {"type": "string", "description": "Day as YYYY-MM-DD. Omit for today."}
TOOL_DEFS = [
    {"name": "get_sales", "description": "Sales total, invoice and line counts for one day, and the same weekday last week.",
     "input_schema": {"type": "object", "properties": {"date": DATE_PROP}}},
    {"name": "get_expiring", "description": "Expiring and expired stock: value at risk and likely-unsold value per horizon "
     "(0 = already expired, 30, 60, 90 days), plus the biggest batches.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_shortages", "description": "Items to reorder: below their minimum, or about to run out before a delivery could arrive. Suggested quantities, grouped by supplier.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_dead_stock", "description": "Stock that has not sold for a long time: count, value, biggest items.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "find_item", "description": "Look up items by name (at least 2 characters): stock on hand, minimum, margin, batches with expiry.",
     "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
    {"name": "get_customer_credit", "description": "Total owed by customers and ageing buckets. Totals only, no customer names.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "get_supplier_dues", "description": "What the pharmacy owes each supplier, and what is overdue.",
     "input_schema": {"type": "object", "properties": {}}},
]


def _get_sales(args: dict) -> dict:
    raw = args.get("date")
    day = date.fromisoformat(raw) if raw else date.today()
    with get_session_factory()() as s:
        if day == date.today():
            ov = build_overview(s)
            return {k: ov[k] for k in ("today", "same_day_last_week", "change_pct")}
        total, lines, invoices = day_stats(s, day)
        return {"date": day.isoformat(), "total": str(total), "lines": lines, "invoices": invoices}


def _get_expiring(_: dict) -> dict:
    sm = summary()
    return {"by_horizon": sm["expiring_by_horizon"], "likely_unsold_value": sm["expiring_likely_unsold_value"],
            "top": [{"item_name": name, "batch_no": a.payload.get("batch_no"), "days_left": a.payload.get("days_left"),
                     "value_at_risk": _money(a.value_at_risk), "likely_unsold_value": _money(a.likely_unsold_value)}
                    for a, name in _top("expiry", 5)]}


def _get_shortages(_: dict) -> dict:
    groups = _groups()
    return {"items_below_minimum": sum(l["reason"] == "shortage" for g in groups for l in g["lines"]),
            "suppliers": [{"supplier_name": g["supplier_name"], "est_total": g["est_total"],
                           "lines": [{"item_name": l["item_name"], "suggested_qty": l["suggested_qty"], "stock": l["stock"],
                                      "days_of_cover": l.get("days_of_cover"), "already_on_order": l.get("on_order_qty", 0)} for l in g["lines"][:8]]}
                          for g in groups]}


def _get_dead_stock(_: dict) -> dict:
    sm = summary()
    return {"items": sm["dead_stock"]["items"], "value": sm["dead_stock"]["value"],
            "top": [{"item_name": name, "value_at_risk": _money(a.value_at_risk), "last_sold_at": a.payload.get("last_sold_at")}
                    for a, name in _top("dead_stock", 5)]}


def _find_item(args: dict) -> dict:
    q = str(args.get("query", "")).strip()
    if len(q) < 2:
        return {"error": "query must be at least 2 characters"}
    found = search(q)["items"][:3]
    return {"matches": [item_detail(i["item_source_id"], "pharmacist") for i in found]} if found else {"matches": []}


def _get_credit(_: dict) -> dict:
    c = credit_customers()
    return {"total_owed": c["total_owed"], "ageing": c["ageing"],
            "customers_with_balance": sum(1 for r in c["customers"] if float(r["balance"]) > 0)}


def _get_dues(_: dict) -> dict:
    return dues_suppliers()


HANDLERS = {"get_sales": _get_sales, "get_expiring": _get_expiring, "get_shortages": _get_shortages,
            "get_dead_stock": _get_dead_stock, "find_item": _find_item, "get_customer_credit": _get_credit,
            "get_supplier_dues": _get_dues}


TOOL_MODULE = {"get_sales": "sales", "get_expiring": "expiry", "get_shortages": "orders",
               "get_dead_stock": "dead_stock", "get_customer_credit": "credit", "get_supplier_dues": "dues"}


def tool_defs() -> list[dict]:
    """Only tools whose module is on are offered to the model."""
    st = states()
    return [t for t in TOOL_DEFS if t["name"] not in TOOL_MODULE or st[TOOL_MODULE[t["name"]]]["enabled"]]


def run_tool(name: str, args: dict) -> tuple[str, bool]:
    """Returns (text for the model, is_error). Never raises: a bad call becomes an error result the model can read."""
    handler = HANDLERS.get(name)
    if handler is None:
        return f"Unknown tool {name}", True
    if name in TOOL_MODULE and not states()[TOOL_MODULE[name]]["enabled"]:
        return "That feature is switched off.", True
    try:
        text = json.dumps(handler(args or {}), default=str)
    except ValueError as exc:
        return f"Invalid input: {exc}", True
    except Exception as exc:  # a failing query must not break the chat
        return f"Tool failed: {type(exc).__name__}", True
    if len(text) > MAX_RESULT_CHARS:
        text = text[:MAX_RESULT_CHARS] + " ...[truncated]"
    return text, False
