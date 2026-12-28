from fastapi import Depends
from app.auth import Cashier, CurrentUser, Pharmacist, log_activity, require
from datetime import date, datetime, timezone

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select

from app.db import get_session_factory
from app.features import enabled_alert_kinds
from app.models import Alert, AlertAction, AppUser
from app.rules.common import get_params, history_covers
from app.rules.engine import apply_action

router = APIRouter()


def _visible(q):
    """Open alerts that are not snoozed."""
    now = datetime.now(timezone.utc)
    return q.where(Alert.status == "open", or_(Alert.snoozed_until.is_(None), Alert.snoozed_until <= now),
                   Alert.kind.in_(enabled_alert_kinds()))


PURCHASE_COSTS = ("est_unit_cost", "est_line_total")  # order costs are a pharmacist matter


def _alert_dict(a: Alert, role: str) -> dict:
    return {
        "id": a.id, "kind": a.kind, "horizon": a.horizon, "status": a.status,
        "assignee": a.assignee, "item_source_id": a.item_source_id, "batch_source_id": a.batch_source_id,
        "value_at_risk": a.value_at_risk, "likely_unsold_value": a.likely_unsold_value,
        "snoozed_until": a.snoozed_until, "first_seen": a.first_seen,
        "payload": {k: v for k, v in a.payload.items() if role != "cashier" or k not in PURCHASE_COSTS},
    }


@router.get("/alerts")
def list_alerts(
    kind: str | None = None,
    horizon: int | None = None,
    status: str = "open",
    limit: int = Query(100, le=500),
    user: CurrentUser = Depends(require("cashier")),
) -> list[dict]:
    """Alerts ranked by value at risk (largest first). Default: open and not snoozed."""
    with get_session_factory()() as s:
        q = select(Alert)
        q = _visible(q) if status == "open" else q.where(Alert.status == status, Alert.kind.in_(enabled_alert_kinds(s)))
        if kind:
            q = q.where(Alert.kind == kind)
        if horizon is not None:
            q = q.where(Alert.horizon == horizon)
        q = q.order_by(Alert.value_at_risk.desc().nulls_last(), Alert.id).limit(limit)
        return [_alert_dict(a, user.role) for a in s.scalars(q)]


@router.get("/alerts/summary", dependencies=[Cashier])
def summary() -> dict:
    """Numbers for the KPI cards (open, not snoozed alerts only)."""
    with get_session_factory()() as s:
        def total(kind, col=Alert.value_at_risk, horizon=None):
            """(sum, alerts, alerts with an unknown figure). The sum is None when every figure is unknown."""
            q = _visible(select(func.sum(col), func.count(), func.count(col)).where(Alert.kind == kind))
            value, rows, known = s.execute(q if horizon is None else q.where(Alert.horizon == horizon)).one()
            return (0 if rows == 0 else value), rows, rows - known

        by_horizon = {}
        for h in (0, 30, 60, 90):
            value, count, _ = total("expiry", horizon=h)
            unsold_h, _, unknown_h = total("expiry", Alert.likely_unsold_value, h)
            by_horizon[str(h)] = {"value_at_risk": value, "batches": count, "likely_unsold_value": unsold_h,
                                  "unsold_unknown": unknown_h}
        expiring, _, _ = total("expiry")
        unsold, _, _ = total("expiry", Alert.likely_unsold_value)
        _, shortages, _ = total("shortage")
        dead_value, dead_count, _ = total("dead_stock")
        over_value, over_count, _ = total("overstock")
        _, stockouts, _ = total("stockout_risk")
        dead_days = get_params(s)["dead_stock_days"]
        unknown_cost = s.scalar(_visible(select(func.count()).where(
            Alert.kind.in_(["expiry", "dead_stock", "overstock"]), Alert.value_at_risk.is_(None))))
        return {
            "alerts_with_unknown_cost": unknown_cost,
            "expiring_by_horizon": by_horizon,
            "expiring_value": expiring,
            "expiring_likely_unsold_value": unsold,
            "items_below_minimum": shortages,
            "stockout_risk": stockouts,
            # with less sales history than the window nobody can say what is dead stock
            "dead_stock": {"items": dead_count, "value": dead_value, "needed_days": dead_days,
                           "known": history_covers(s, date.today(), dead_days)},
            "overstock": {"items": over_count, "value": over_value},
        }


def _assignees(s, user: CurrentUser) -> list[dict]:
    """People who can act on an alert."""
    rows = [{"username": u.username, "name": u.display_name or u.username} for u in s.scalars(
        select(AppUser).where(AppUser.active.is_(True), AppUser.role.in_(["pharmacist", "owner"])).order_by(AppUser.username))]
    return rows or [{"username": user.username, "name": user.username}]


@router.get("/alerts/assignees")
def assignees(user: CurrentUser = Depends(require("pharmacist"))) -> list[dict]:
    with get_session_factory()() as s:
        return _assignees(s, user)


class ActionIn(BaseModel):
    action: str
    snoozed_until: datetime | None = None
    assignee: str | None = None
    outcome: str | None = None
    note: str | None = None
    actor: str | None = None


@router.post("/alerts/{alert_id}/actions")
def post_action(alert_id: int, body: ActionIn, user: CurrentUser = Depends(require("pharmacist"))) -> dict:
    with get_session_factory()() as s:
        alert = s.get(Alert, alert_id)
        if alert is not None and alert.kind not in enabled_alert_kinds(s):
            raise HTTPException(404, "alert not found")
        if body.action == "assigned" and body.assignee not in {u["username"] for u in _assignees(s, user)}:
            raise HTTPException(422, "assignee must be an active pharmacist or owner")
        try:
            row = apply_action(s, alert_id, **{**body.model_dump(), "actor": user.username})
        except LookupError as exc:
            raise HTTPException(404, str(exc))
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        log_activity(user, "alert_action", str(alert_id), {"action": body.action, **({"outcome": body.outcome} if body.outcome else {})})
        return {"id": row.id, "alert_id": alert_id, "action": row.action}


@router.get("/alerts/{alert_id}/actions", dependencies=[Pharmacist])
def alert_history(alert_id: int) -> list[dict]:
    """What staff did with this alert, newest first."""
    with get_session_factory()() as s:
        alert = s.get(Alert, alert_id)
        if alert is None or alert.kind not in enabled_alert_kinds(s):
            raise HTTPException(404, "alert not found")
        rows = s.scalars(select(AlertAction).where(AlertAction.alert_id == alert_id).order_by(AlertAction.id.desc()))
        return [{"action": r.action, "outcome": r.outcome, "note": r.note, "assignee": r.assignee, "actor": r.actor,
                 "snoozed_until": r.snoozed_until, "created_at": r.created_at} for r in rows]
