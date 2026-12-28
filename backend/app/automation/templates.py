"""Tasks made from the fixed templates. Running it again makes nothing new: each task has a key that is used once."""
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.api.alerts import _visible
from app.api.orders import history
from app.automation import config
from app.features import states
from app.models import Alert, Task

WEEKLY_DUE_DAYS = 2  # placeholder, to be agreed with the pharmacist


def _week(day: date) -> str:
    year, week, _ = day.isocalendar()
    return f"{year}-W{week:02d}"


def _expiry_batches(s, *horizons: int) -> int:
    return s.scalar(_visible(select(func.count()).where(Alert.kind == "expiry", Alert.horizon.in_(horizons))))


def _candidates(s, name: str, today: date) -> list[dict]:
    if name == "weekly_expiry_check":
        return [{"title": "Check the stock that expires soon", "dedupe_key": f"{name}:{_week(today)}",
                 "due_on": today + timedelta(days=WEEKLY_DUE_DAYS), "data": {"batches": _expiry_batches(s, 0, 30, 60, 90)}}]
    if name == "remove_expired":
        n = _expiry_batches(s, 0)
        return [{"title": "Take expired stock off the shelves", "dedupe_key": f"{name}:{_week(today)}",
                 "due_on": today, "data": {"batches": n}}] if n else []
    return [{"title": f"Follow up late order {o['id']}", "dedupe_key": f"{name}:{o['id']}", "due_on": today,
             "data": {"order_id": o["id"], "supplier_name": o["supplier_name"]}}
            for o in history(limit=200) if o["state"] == "late"]


def run_templates(session_factory, today: date | None = None) -> dict[str, int]:
    """template -> tasks made. The weekly ones wait while the last task from the same template is still open."""
    today = today or date.today()
    made = {}
    with session_factory() as s:
        st = states(s)
        if not st["tasks"]["enabled"]:
            return made
        chosen = config.read(s)["templates"]
        for name, module in config.TEMPLATES.items():
            if not chosen[name] or not st[module]["enabled"]:
                continue
            if name != "late_orders" and s.scalar(select(Task.id).where(Task.template == name, Task.status == "open").limit(1)):
                continue
            made[name] = 0
            for c in _candidates(s, name, today):
                new = s.scalar(insert(Task).values(status="open", source="template", template=name, **c)
                               .on_conflict_do_nothing(index_elements=["dedupe_key"]).returning(Task.id))
                made[name] += new is not None
        s.commit()
    return made
