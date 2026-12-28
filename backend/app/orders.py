"""Approved orders: what is still on its way, matched with the purchases that later appear in the source.

The companion never places an order. "On order" means: staff approved it here, and the goods have not shown up yet."""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import OrderDraft, PurchaseLine


def local_day(moment) -> date:
    return moment.astimezone().date()


def receipts(session: Session) -> dict[int, dict[str, dict]]:
    """order id -> item -> {ordered, received, received_value}. Each received unit counts for one order only,
    the oldest first. A purchase counts when it was first seen after the approval and is not dated before it."""
    orders = list(session.scalars(select(OrderDraft).where(
        OrderDraft.status != "cancelled", OrderDraft.purchases_seen.is_not(None)).order_by(OrderDraft.id)))
    out: dict[int, dict[str, dict]] = {}
    if not orders:
        return out
    items = {l["item_source_id"] for o in orders for l in o.lines}
    rows: dict[str, list[list]] = defaultdict(list)  # item -> [purchase, units not yet matched]
    for p in session.scalars(select(PurchaseLine).where(
            PurchaseLine.item_source_id.in_(items), PurchaseLine.quantity > 0,
            PurchaseLine.id > orders[0].purchases_seen).order_by(PurchaseLine.purchased_at, PurchaseLine.id)):
        rows[p.item_source_id].append([p, p.quantity])
    for o in orders:
        first = local_day(o.approved_at)
        last = local_day(o.ended_at) if o.ended_at else None
        out[o.id] = {}
        for line in o.lines:
            entry = {"ordered": line["qty"], "received": 0, "received_value": Decimal(0)}
            for row in rows[line["item_source_id"]]:
                p, left = row
                if (not left or p.id <= o.purchases_seen or p.purchased_at.date() < first
                        or (last and p.purchased_at.date() > last)
                        or (o.supplier_source_id and p.supplier_source_id
                            and p.supplier_source_id != o.supplier_source_id)):
                    continue
                take = min(left, entry["ordered"] - entry["received"])
                row[1] -= take
                entry["received"] += take
                entry["received_value"] += take * p.unit_cost
            out[o.id][line["item_source_id"]] = entry
    return out


def order_state(order: OrderDraft, received: dict[str, dict] | None, as_of: date, wait_days: int) -> str:
    """cancelled | closed | untracked | received | late | partly_received | waiting"""
    if order.status in ("cancelled", "closed"):
        return order.status
    if received is None:
        return "untracked"  # approved before receipts were tracked
    if all(r["received"] >= r["ordered"] for r in received.values()):
        return "received"
    if local_day(order.approved_at) < as_of - timedelta(days=wait_days):
        return "late"  # no longer counted as on order, so the items are suggested again
    return "partly_received" if any(r["received"] for r in received.values()) else "waiting"


def open_lines(session: Session, as_of: date, wait_days: int) -> list[tuple[dict, int]]:
    """(order line, units still to come) for every order that is still expected."""
    got = receipts(session)
    out = []
    for o in session.scalars(select(OrderDraft).where(OrderDraft.id.in_(list(got)))):
        if order_state(o, got[o.id], as_of, wait_days) in ("waiting", "partly_received"):
            for line in o.lines:
                r = got[o.id][line["item_source_id"]]
                if r["ordered"] > r["received"]:
                    out.append((line, r["ordered"] - r["received"]))
    return out


def on_order(session: Session, as_of: date, wait_days: int) -> dict[str, int]:
    out: dict[str, int] = defaultdict(int)
    for line, left in open_lines(session, as_of, wait_days):
        out[line["item_source_id"]] += left
    return dict(out)


def last_costs(session: Session, items: set[str] | None = None) -> dict[str, Decimal]:
    """Latest known purchase cost per item."""
    q = select(PurchaseLine.item_source_id, PurchaseLine.unit_cost).order_by(PurchaseLine.purchased_at, PurchaseLine.id)
    if items is not None:
        q = q.where(PurchaseLine.item_source_id.in_(items))
    return dict(session.execute(q).all())  # oldest first, so the latest purchase wins


def newest_purchase_id(session: Session) -> int:
    return session.scalar(select(func.max(PurchaseLine.id))) or 0
