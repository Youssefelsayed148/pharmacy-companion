"""What the owner switched on: task templates and scheduled Telegram messages. Everything is off by default."""
from sqlalchemy.orm import Session

from app.models import Setting

KEY = "automation"
TEMPLATES = {"weekly_expiry_check": "expiry", "remove_expired": "expiry", "late_orders": "orders"}  # name -> module
SENDS = ("daily", "weekly", "monthly", "alerts")


def read(session: Session) -> dict[str, dict[str, bool]]:
    row = session.get(Setting, KEY)
    saved = row.value if row else {}
    return {"templates": {k: bool(saved.get("templates", {}).get(k)) for k in TEMPLATES},
            "sends": {k: bool(saved.get("sends", {}).get(k)) for k in SENDS}}


def write(session: Session, changes: dict[str, dict[str, bool]]) -> None:
    current = read(session)
    value = {part: {**current[part], **changes.get(part, {})} for part in current}
    row = session.get(Setting, KEY)
    if row is None:
        session.add(Setting(key=KEY, value=value))
    else:
        row.value = value
    session.commit()
