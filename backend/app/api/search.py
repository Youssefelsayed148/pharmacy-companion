from app.auth import Cashier
from fastapi import APIRouter
from sqlalchemy import or_, select

from app.db import get_session_factory
from app.features import states
from app.models import Batch, Item, Supplier

router = APIRouter()
LIMIT = 6


def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


@router.get("/search", dependencies=[Cashier])
def search(q: str = "") -> dict:
    """Command-palette search over items, batch numbers and suppliers. Needs at least 2 characters."""
    q = q.strip()
    if len(q) < 2:
        return {"items": [], "batches": [], "suppliers": []}
    pattern = _like(q)
    with get_session_factory()() as s:
        items = [{"item_source_id": i.source_id, "name": i.name} for i in s.scalars(
            select(Item).where(or_(Item.name.ilike(pattern, escape="\\"), Item.barcode == q)).order_by(Item.name).limit(LIMIT))]
        batches = [{"batch_source_id": b.source_id, "batch_no": b.batch_no,
                    "item_source_id": b.item_source_id, "item_name": name}
                   for b, name in s.execute(
                       select(Batch, Item.name).join(Item, Item.source_id == Batch.item_source_id)
                       .where(Batch.batch_no.ilike(pattern, escape="\\")).order_by(Batch.batch_no).limit(LIMIT))]
        st = states(s)
        if not st["expiry"]["enabled"]:
            batches = []
        suppliers = [] if not (st["orders"]["enabled"] or st["dues"]["enabled"]) else [{"supplier_source_id": x.source_id, "name": x.name} for x in s.scalars(
            select(Supplier).where(Supplier.name.ilike(pattern, escape="\\")).order_by(Supplier.name).limit(LIMIT))]
    return {"items": items, "batches": batches, "suppliers": suppliers}
