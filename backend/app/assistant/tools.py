"""The ONLY things the language model can do: call these fixed functions.

Each tool names the modules it needs and the lowest role that may use it. Both are checked when the tools are offered
and again when one is run, for the person who asks. The model cannot run SQL and cannot change anything: a draft tool
only stores a proposal that a person must confirm. Customers are returned as totals only (no names)."""
import json
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import func, select

from app.api.alerts import _alert_dict, summary
from app.api.assistant import _money, _top
from app.api.credit import customers as credit_customers
from app.api.dues import suppliers as dues_suppliers
from app.api.orders import _groups, budget, history
from app.api.sales import build_overview, day_stats
from app.api.search import search
from app.api.stock import item_detail
from app.api.tasks import TaskIn
from app.auth import RANK, CurrentUser
from app.db import get_session_factory
from app.features import enabled_alert_kinds, states
from app.models import Alert, AssistantDraft, SaleLine
from app.reports.period import build_period, is_behind, last_read

log = logging.getLogger(__name__)
MAX_RESULT_CHARS = 8000
OFF = "That feature is switched off."
PHARMACY, COMPANION = "pharmacy system (read-only copy)", "typed into the companion by staff"
DATE_PROP = {"type": "string", "description": "Day as YYYY-MM-DD. Omit for today."}


def _get_sales(args: dict, user: CurrentUser) -> dict:
    raw = args.get("date")
    day = date.fromisoformat(raw) if raw else date.today()
    with get_session_factory()() as s:
        if day == date.today():
            ov = build_overview(s)
            return {k: ov[k] for k in ("today", "same_day_last_week", "change_pct")}
        oldest, read_until = s.scalar(select(func.min(SaleLine.sold_at))), last_read(s)
        if oldest is None or read_until is None or not oldest.date() <= day <= read_until.date():
            return {"date": day.isoformat(), "total": None, "lines": None, "invoices": None}  # not read: unknown, not 0
        total, lines, invoices = day_stats(s, day)
        return {"date": day.isoformat(), "total": str(total), "lines": lines, "invoices": invoices}


def _get_expiring(_: dict, user: CurrentUser) -> dict:
    sm = summary()
    return {"by_horizon": sm["expiring_by_horizon"], "likely_unsold_value": sm["expiring_likely_unsold_value"],
            "top": [{"item_name": name, "batch_no": a.payload.get("batch_no"), "days_left": a.payload.get("days_left"),
                     "value_at_risk": _money(a.value_at_risk), "likely_unsold_value": _money(a.likely_unsold_value)}
                    for a, name in _top("expiry", 5)]}


def _get_shortages(_: dict, user: CurrentUser) -> dict:
    groups = _groups()
    return {"items_below_minimum": sum(l["reason"] == "shortage" for g in groups for l in g["lines"]),
            "suppliers": [{"supplier_name": g["supplier_name"], "est_total": g["est_total"],
                           "supplier_source_id": g["supplier_source_id"],
                           "lines": [{"item_name": l["item_name"], "suggested_qty": l["suggested_qty"], "stock": l["stock"],
                                      "days_of_cover": l.get("days_of_cover"), "already_on_order": l.get("on_order_qty", 0)} for l in g["lines"][:8]]}
                          for g in groups]}


def _get_dead_stock(_: dict, user: CurrentUser) -> dict:
    sm = summary()
    dead = sm["dead_stock"]
    if not dead["known"]:  # an empty list would read as "no dead stock"
        return {"items": None, "value": None, "why_unknown": f"needs {dead['needed_days']} days of sales history"}
    return {"items": dead["items"], "value": dead["value"],
            "top": [{"item_name": name, "value_at_risk": _money(a.value_at_risk), "last_sold_at": a.payload.get("last_sold_at")}
                    for a, name in _top("dead_stock", 5)]}


def _find_item(args: dict, user: CurrentUser) -> dict:
    q = str(args.get("query", "")).strip()
    if len(q) < 2:
        raise ValueError("query must be at least 2 characters")
    matches = [item_detail(i["item_source_id"], user.role) for i in search(q)["items"][:3]]
    if not states()["sales"]["enabled"]:
        matches = [{k: v for k, v in m.items() if k not in ("units_30d", "sales_14d")} for m in matches]
    return {"matches": matches}


def _get_credit(_: dict, user: CurrentUser) -> dict:
    c = credit_customers()
    return {"total_owed": c["total_owed"], "ageing": c["ageing"],
            "customers_with_balance": sum(1 for r in c["customers"] if float(r["balance"]) > 0)}


def _get_dues(_: dict, user: CurrentUser) -> dict:
    return dues_suppliers()


def _get_overstock(_: dict, user: CurrentUser) -> dict:
    sm = summary()
    return {"items": sm["overstock"]["items"], "value_of_the_excess": sm["overstock"]["value"],
            "top": [{"item_name": name, "excess_value": _money(a.value_at_risk),
                     **{k: a.payload.get(k) for k in ("stock", "excess_units", "days_of_cover", "limit_days")}}
                    for a, name in _top("overstock", 8)]}


def _get_running_out(_: dict, user: CurrentUser) -> dict:
    rows = [{"item_name": name, "below_minimum": a.kind == "shortage",
             **{k: a.payload.get(k) for k in ("stock", "min_qty", "days_of_cover", "daily_rate", "lead_time_days", "on_order_qty")}}
            for kind in ("shortage", "stockout_risk") for a, name in _top(kind, 500)]
    rows.sort(key=lambda r: (r["stock"] > 0, r["days_of_cover"] is None, r["days_of_cover"] or 0, r["item_name"]))
    return {"items": len(rows), "out_of_stock": sum(r["stock"] <= 0 for r in rows), "soonest_first": rows[:15],
            "how": "days_of_cover = stock / average daily sales. An item is listed when it is below its minimum, "
                   "or runs out before a delivery could arrive (lead_time_days)."}


def _explain_risk(args: dict, user: CurrentUser) -> dict:
    q = str(args.get("query", "")).strip()
    if len(q) < 2:
        raise ValueError("query must be at least 2 characters")
    out = []
    for found in search(q)["items"][:2]:
        item = item_detail(found["item_source_id"], user.role)
        with get_session_factory()() as s:
            alerts = list(s.scalars(select(Alert).where(
                Alert.item_source_id == item["item_source_id"], Alert.status != "resolved",
                Alert.kind.in_(enabled_alert_kinds(s))).order_by(Alert.id)))
        out.append({"item_name": item["name"], "stock": item["stock"], "min_qty": item["min_qty"],
                    "daily_rate": item["daily_rate"], "days_of_cover": item["days_of_cover"], "batches": item["batches"],
                    "open_risks": [{"kind": a.kind, "status": a.status, "value_at_risk": _money(a.value_at_risk),
                                    "numbers_behind_it": _alert_dict(a, user.role)["payload"]} for a in alerts]})
    return {"matches": out, "how": "The batch that expires first is assumed to be sold first. A batch is at risk when the "
                                   "average daily sales cannot sell it before it expires."}


def _get_period(args: dict, user: CurrentUser) -> dict:
    period = args.get("period")
    if period not in ("week", "month"):
        raise ValueError("period must be week or month")
    end = min(date.fromisoformat(args["end_date"]) if args.get("end_date") else date.today(), date.today())
    with get_session_factory()() as s:
        return build_period(s, period, end)


def _get_open_orders(_: dict, user: CurrentUser) -> dict:
    rows = [o for o in history(limit=200) if o["state"] in ("waiting", "partly_received", "late")]
    return {"orders": len(rows), "late": sum(o["state"] == "late" for o in rows),
            "list": [{"order_id": o["id"], "supplier_name": o["supplier_name"], "state": o["state"], "total": o["total"],
                      "approved_on": o["approved_at"].astimezone().date(),
                      "lines": [{k: l.get(k) for k in ("item_name", "qty", "received_qty")} for l in o["lines"][:10]]}
                     for o in rows]}


def _get_budget(_: dict, user: CurrentUser) -> dict:
    return budget()


def _store_draft(kind: str, content: dict, user: CurrentUser) -> dict:
    with get_session_factory()() as s:
        row = AssistantDraft(kind=kind, content=content, status="draft", created_by=user.username)
        s.add(row)
        s.commit()
        return {"draft_id": row.id, "status": "draft: no effect until the person confirms it", "content": content}


def _draft_task(args: dict, user: CurrentUser) -> dict:
    task = TaskIn(title=args.get("title"), note=args.get("note"), due_on=args.get("due_on"))
    return _store_draft("task", task.model_dump(mode="json"), user)


def _draft_order(args: dict, user: CurrentUser) -> dict:
    """The model picks a supplier and items. Quantities and costs come from the order suggestions."""
    wanted = args.get("item_names")
    if wanted is not None and not isinstance(wanted, list):
        raise ValueError("item_names must be a list")
    group = next((g for g in _groups() if g["supplier_source_id"] is not None
                  and g["supplier_source_id"] == args.get("supplier_source_id")), None)
    if group is None:
        raise ValueError("no suggestions for that supplier_source_id; use one from get_shortages")
    lines = [l for l in group["lines"] if l["suggested_qty"] and (not wanted or l["item_name"] in wanted)]
    if not lines:
        raise ValueError("nothing to order: no matching item has a suggested quantity")
    return _store_draft("order", {
        "request_id": uuid.uuid4().hex, "supplier_source_id": group["supplier_source_id"], "supplier_name": group["supplier_name"],
        "lines": [{"item_source_id": l["item_source_id"], "item_name": l["item_name"], "qty": l["suggested_qty"],
                   "est_unit_cost": l["est_unit_cost"], "on_order_qty": l["on_order_qty"]} for l in lines]}, user)


@dataclass(frozen=True)
class Tool:
    name: str
    handler: Callable[[dict, CurrentUser], dict]
    description: str
    modules: tuple[str, ...]  # all must be on
    min_role: str
    source: str = PHARMACY
    properties: dict = field(default_factory=dict)
    required: tuple[str, ...] = ()
    draft: bool = False


_QUERY = {"query": {"type": "string", "description": "Part of the item name, or its barcode."}}
TOOLS = {t.name: t for t in (
    Tool("get_sales", _get_sales, "Sales total, invoice and line counts for one day, and the same weekday last week.",
         ("sales",), "pharmacist", properties={"date": DATE_PROP}),
    Tool("get_expiring", _get_expiring, "Expiring and expired stock: value at risk and likely-unsold value per horizon "
         "(0 = already expired, 30, 60, 90 days), plus the biggest batches.", ("expiry",), "cashier"),
    Tool("get_shortages", _get_shortages, "Items to reorder: below their minimum, or about to run out before a delivery "
         "could arrive. Suggested quantities, grouped by supplier.", ("orders",), "pharmacist"),
    Tool("get_running_out", _get_running_out, "Which items are out of stock or run out soonest, and in how many days.",
         ("shortage",), "cashier"),
    Tool("get_dead_stock", _get_dead_stock, "Stock that has not sold for a long time: count, value, biggest items.",
         ("dead_stock",), "cashier"),
    Tool("get_overstock", _get_overstock, "Items that do sell but hold far more stock than needed: count, value of the "
         "excess, biggest items.", ("overstock",), "cashier"),
    Tool("find_item", _find_item, "Look up items by name (at least 2 characters): stock on hand, minimum, margin, batches "
         "with expiry.", (), "cashier", properties=_QUERY, required=("query",)),
    Tool("explain_item_risk", _explain_risk, "Why an item is at risk of expiring, running out or being overstocked: the "
         "numbers behind each alert, its batches and its sales pace.", (), "cashier", properties=_QUERY, required=("query",)),
    Tool("get_period_summary", _get_period, "Weekly or monthly summary: sales, change from the period before, returns, "
         "estimated margin, purchases, cash differences, stock value and balances.", ("reports",), "pharmacist",
         properties={"period": {"type": "string", "enum": ["week", "month"],
                                "description": "week = 7 days ending on end_date; month = its calendar month up to end_date"},
                     "end_date": DATE_PROP}, required=("period",)),
    Tool("get_orders_on_the_way", _get_open_orders, "Approved orders that have not fully arrived, and which are late.",
         ("orders",), "pharmacist"),
    Tool("get_purchase_budget", _get_budget, "This month's purchasing budget: bought so far, on order, left.",
         ("orders",), "pharmacist"),
    Tool("get_customer_credit", _get_credit, "Total owed by customers and ageing buckets. Totals only, no customer names.",
         ("credit",), "pharmacist", COMPANION),
    Tool("get_supplier_dues", _get_dues, "What the pharmacy owes each supplier, and what is overdue.",
         ("dues",), "pharmacist", COMPANION),
    Tool("draft_task", _draft_task, "Prepare a task for staff as a DRAFT. It has no effect until the person confirms it.",
         ("tasks",), "pharmacist", COMPANION, draft=True, required=("title",),
         properties={"title": {"type": "string", "description": "Up to 200 characters."}, "note": {"type": "string"},
                     "due_on": {"type": "string", "description": "YYYY-MM-DD"}}),
    Tool("draft_order", _draft_order, "Prepare an order for one supplier as a DRAFT, from the current suggestions. The "
         "quantities and costs are filled in by the companion. It is not approved and not sent.", ("orders", "tasks"), "pharmacist",
         draft=True, required=("supplier_source_id",),
         properties={"supplier_source_id": {"type": "string", "description": "From get_shortages."},
                     "item_names": {"type": "array", "items": {"type": "string"},
                                    "description": "Exact item names. Omit for every suggested item."}}),
)}


def _refusal(tool: Tool, user: CurrentUser, st: dict) -> str | None:
    if any(not st[m]["enabled"] for m in tool.modules):
        return OFF
    if RANK[user.role] < RANK[tool.min_role]:
        return f"Not allowed: this needs the {tool.min_role} role."
    return None


def is_draft_tool(name: str) -> bool:
    return name in TOOLS and TOOLS[name].draft


def tool_defs(user: CurrentUser) -> list[dict]:
    """Only the tools this person may use, of modules that are on, are offered to the model."""
    st = states()
    return [{"name": t.name, "description": t.description,
             "input_schema": {"type": "object", "properties": t.properties, "required": list(t.required)}}
            for t in TOOLS.values() if _refusal(t, user, st) is None]


def _unknown(value, path: str = "") -> list[str]:
    """Paths of the fields without a value, so that "not known" is stated and never read as zero."""
    if isinstance(value, dict):
        return [p for k, v in value.items() for p in _unknown(v, f"{path}.{k}" if path else str(k))]
    if isinstance(value, list):
        return [p for v in value for p in _unknown(v, f"{path}[]")]
    return [path] if value is None else []


def _meta(tool: Tool, data: dict) -> dict:
    now = datetime.now()
    if tool.source == COMPANION:
        read_until, stale = now, False
    else:
        with get_session_factory()() as s:
            read_until = last_read(s)
        stale = is_behind(read_until, now)
    return {"source": tool.source, "data_until": read_until.isoformat(timespec="minutes") if read_until else None,
            "stale": stale, "unknown": list(dict.fromkeys(_unknown(data)))[:20]}


def _lists(value) -> list[list]:
    children = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return ([value] if isinstance(value, list) else []) + [x for c in children for x in _lists(c)]


def _fit(result: dict) -> str:
    """JSON that stays valid: when it is too long, the longest lists lose their last rows, and it says so.
    JSON quoting keeps text from the pharmacy inside its field, whatever it contains."""
    while len(text := json.dumps(result, ensure_ascii=False, default=str)) > MAX_RESULT_CHARS:
        longest = max(_lists(result["pharmacy_data"]), key=len, default=[])
        if len(longest) < 2:
            raise ValueError("the result is too long; ask for something narrower")
        del longest[(len(longest) + 1) // 2:]
        result["_meta"]["truncated"] = True
    return text


def run_tool(name: str, args: dict, user: CurrentUser) -> tuple[str, bool]:
    """Returns (text for the model, is_error). Never raises: a bad call becomes an error result the model can read."""
    tool = TOOLS.get(name)
    if tool is None:
        return "Unknown tool", True
    refusal = _refusal(tool, user, states())
    if refusal:
        return refusal, True
    try:
        data = tool.handler(args if isinstance(args, dict) else {}, user)
        return _fit({"_meta": _meta(tool, data), "pharmacy_data": data}), False
    except ValidationError as exc:
        return "Invalid input: " + "; ".join(f"{e['loc'][0]}: {e['msg']}" for e in exc.errors() if e["loc"]), True
    except ValueError as exc:
        return f"Invalid input: {exc}", True
    except HTTPException as exc:
        return f"Not available: {exc.detail}", True
    except Exception as exc:  # a failing query must not break the chat
        log.exception("tool %s failed", name)
        return f"Tool failed: {type(exc).__name__}", True
