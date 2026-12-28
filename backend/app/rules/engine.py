"""Turns rule results into alerts. Idempotent: a second run changes nothing except last_seen.

Staff actions are kept: a handled alert stays handled while its condition is true; an alert whose
condition clears becomes resolved, and reopens if the condition returns.
"""
from datetime import date, datetime, timezone

from decimal import Decimal

from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.models import Alert, AlertAction, KpiSnapshot
from app.rules.dead_stock import dead_stock_candidates
from app.rules.overstock import overstock_candidates
from app.rules.expiry import expiry_candidates
from app.rules.shortage import shortage_candidates, stockout_candidates

OUTCOMES = ("returned", "moved", "discounted", "written_off", "ordered", "not_needed", "other")
RULES = {
    "expiry": expiry_candidates,
    "shortage": shortage_candidates,
    "stockout_risk": stockout_candidates,
    "overstock": overstock_candidates,
    "dead_stock": dead_stock_candidates,
}


def run_rules(session_factory, as_of: date | None = None, kinds: list[str] | None = None) -> dict:
    as_of = as_of or date.today()
    now = datetime.now(timezone.utc)
    result = {}
    with session_factory() as s:
        for kind in list(RULES) if kinds is None else kinds:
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
                    alert.status, alert.resolved_at, alert.snoozed_until, alert.assignee = "open", None, None, None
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
        _snapshot_kpis(s, as_of, now)
        s.commit()
    return result


def _snapshot_kpis(s, day: date, now: datetime) -> None:
    """Store today's KPI values (open, not snoozed alerts) so the screens can draw sparklines."""
    def visible(q):
        return q.where(Alert.status == "open", or_(Alert.snoozed_until.is_(None), Alert.snoozed_until <= now))

    def value_of(kind):
        """None when there are alerts but not one has a known value."""
        total, count = s.execute(visible(select(func.sum(Alert.value_at_risk), func.count()).where(Alert.kind == kind))).one()
        return total if count else 0

    below = s.scalar(visible(select(func.count()).where(Alert.kind == "shortage")))
    for key, value in (("expiring_value", value_of("expiry")), ("items_below_minimum", below),
                       ("dead_stock_value", value_of("dead_stock"))):
        if value is None:  # unknown: no point in the history rather than a zero
            s.execute(delete(KpiSnapshot).where(KpiSnapshot.day == day, KpiSnapshot.key == key))
            continue
        stmt = insert(KpiSnapshot).values(day=day, key=key, value=Decimal(value))
        s.execute(stmt.on_conflict_do_update(index_elements=["day", "key"], set_={"value": stmt.excluded.value}))


def apply_action(
    session, alert_id: int, action: str, snoozed_until: datetime | None = None,
    assignee: str | None = None, note: str | None = None, actor: str | None = None,
    outcome: str | None = None,
) -> AlertAction:
    if action not in ("done", "postponed", "assigned"):
        raise ValueError("action must be done, postponed or assigned")
    if outcome is not None and (action != "done" or outcome not in OUTCOMES):
        raise ValueError("outcome goes with done and must be one of: " + ", ".join(OUTCOMES))
    alert = session.get(Alert, alert_id)
    if alert is None:
        raise LookupError("alert not found")
    if outcome == "discounted" and alert.horizon == 0:
        raise ValueError("expired stock must not be sold")
    if action == "postponed":
        if snoozed_until is None:
            raise ValueError("postponed needs snoozed_until")
        alert.snoozed_until = snoozed_until
    elif action == "done":
        alert.status = "handled"
    elif not assignee:
        raise ValueError("assigned needs assignee")
    else:
        alert.assignee = assignee
    row = AlertAction(alert_id=alert_id, action=action, snoozed_until=snoozed_until,
                      assignee=assignee, note=note, actor=actor, outcome=outcome)
    session.add(row)
    session.commit()
    return row
