"""Turns rule results into alerts. Idempotent: a second run changes nothing except last_seen.

Staff actions are kept: a handled alert stays handled while its condition is true; an alert whose
condition clears becomes resolved, and reopens if the condition returns.
"""
from datetime import date, datetime, timezone

from sqlalchemy import select

from app.models import Alert, AlertAction
from app.rules.dead_stock import dead_stock_candidates
from app.rules.expiry import expiry_candidates
from app.rules.shortage import shortage_candidates

RULES = {
    "expiry": expiry_candidates,
    "shortage": shortage_candidates,
    "dead_stock": dead_stock_candidates,
}


def run_rules(session_factory, as_of: date | None = None, kinds: list[str] | None = None) -> dict:
    as_of = as_of or date.today()
    now = datetime.now(timezone.utc)
    result = {}
    with session_factory() as s:
        for kind in kinds or list(RULES):
            candidates = {c.key: c for c in RULES[kind](s, as_of)}
            existing = {a.key: a for a in s.scalars(select(Alert).where(Alert.kind == kind))}
            new = resolved = reopened = 0
            for key, c in candidates.items():
                alert = existing.get(key)
                if alert is None:
                    alert = Alert(key=key, kind=kind, status="open", first_seen=now)
                    s.add(alert)
                    new += 1
                elif alert.status == "resolved":
                    alert.status, alert.resolved_at, alert.snoozed_until = "open", None, None
                    reopened += 1
                alert.horizon = c.horizon
                alert.item_source_id = c.item_source_id
                alert.batch_source_id = c.batch_source_id
                alert.value_at_risk = c.value_at_risk
                alert.likely_unsold_value = c.likely_unsold_value
                alert.payload = c.payload
                alert.last_seen = now
            for key, alert in existing.items():
                if key not in candidates and alert.status != "resolved":
                    alert.status, alert.resolved_at = "resolved", now
                    resolved += 1
            result[kind] = {"active": len(candidates), "new": new, "reopened": reopened, "resolved": resolved}
        s.commit()
    return result


def apply_action(
    session, alert_id: int, action: str, snoozed_until: datetime | None = None,
    assignee: str | None = None, note: str | None = None, actor: str | None = None,
) -> AlertAction:
    if action not in ("done", "postponed", "assigned"):
        raise ValueError("action must be done, postponed or assigned")
    alert = session.get(Alert, alert_id)
    if alert is None:
        raise LookupError("alert not found")
    if action == "postponed":
        if snoozed_until is None:
            raise ValueError("postponed needs snoozed_until")
        alert.snoozed_until = snoozed_until
    elif action == "done":
        alert.status = "handled"
    elif not assignee:
        raise ValueError("assigned needs assignee")
    row = AlertAction(alert_id=alert_id, action=action, snoozed_until=snoozed_until,
                      assignee=assignee, note=note, actor=actor)
    session.add(row)
    session.commit()
    return row
