"""How long the companion keeps its own logs. The periods are the owner's decision: with none set, nothing is removed.

Only what is listed in POLICIES can ever be cleaned. Synced data, money records, orders, alerts and shifts have no
policy, so no setting can reach them. Open tasks, waiting drafts and messages that are not settled are never removed."""
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.orm import Session

from app.auth import log_activity
from app.db import get_session_factory
from app.models import (ActivityLog, AppSession, AssistantDraft, AssistantRun, NotificationLog, OrderDraft, OutboundMessage,
                        ReportRun, Setting, SyncRun, Task)
from app.sync.runlog import run_logged

SETTING_KEY = "retention"
MAX_DAYS = 3650


@dataclass(frozen=True)
class Policy:
    model: type
    at: object  # age is counted from this column
    min_days: int
    keep_latest_per: tuple = ()  # the newest row of each group stays, so the status screens keep working
    only: Callable[[], list] | None = None  # further conditions a row must meet, whatever its age


def _ended_tasks() -> list:
    """Not a follow-up of an order that is late now: without its row the same task would be made again."""
    from app.api.orders import history
    late = [f"late_orders:{o['id']}" for o in history(limit=200) if o["state"] == "late"]
    return [Task.status.in_(("done", "cancelled")), func.coalesce(Task.dedupe_key, "").not_in(late)]


def _decided_drafts() -> list:
    """An order draft counts as decided when an order was made from it; its own status does not change then."""
    ordered = select(OrderDraft.request_id).where(OrderDraft.request_id.is_not(None))
    return [or_(AssistantDraft.status.in_(("confirmed", "dismissed")),
                and_(AssistantDraft.kind == "order", AssistantDraft.content["request_id"].astext.in_(ordered)))]


def _settled_messages() -> list:
    """The row of a (key, day) is what stops a second send, so it stays while that day can still be queued."""
    from app.automation.outbox import CATCH_UP_DAYS
    return [OutboundMessage.status.in_(("sent", "skipped", "failed")),
            OutboundMessage.day < date.today() - timedelta(days=CATCH_UP_DAYS + 1)]


POLICIES: dict[str, Policy] = {
    # The audit trail: the minimum is a placeholder for the owner to approve, and cannot be lowered in the app.
    "activity": Policy(ActivityLog, ActivityLog.at, 180),
    "sessions": Policy(AppSession, AppSession.expires_at, 1),  # counted from expiry: a live session is never removed
    "sync_runs": Policy(SyncRun, SyncRun.started_at, 7, (SyncRun.kind, SyncRun.status)),
    "notifications": Policy(NotificationLog, NotificationLog.created_at, 7, (NotificationLog.kind, NotificationLog.status)),
    "reports": Policy(ReportRun, ReportRun.started_at, 7, (ReportRun.kind, ReportRun.status)),
    "assistant": Policy(AssistantRun, AssistantRun.asked_at, 32),  # a full month, or the monthly limit would start again
    "drafts": Policy(AssistantDraft, func.coalesce(AssistantDraft.decided_at, AssistantDraft.created_at), 1, only=_decided_drafts),
    "tasks": Policy(Task, Task.ended_at, 8, only=_ended_tasks),  # over a week: the weekly tasks are made once a week
    "messages": Policy(OutboundMessage, OutboundMessage.updated_at, 7, only=_settled_messages),
}


def read(session: Session) -> dict[str, int | None]:
    row = session.get(Setting, SETTING_KEY)
    chosen = row.value if row else {}
    return {k: chosen.get(k) for k in POLICIES}


def validate(periods: dict) -> None:
    for key, days in periods.items():
        if key not in POLICIES:
            raise ValueError(f"unknown log: {key}")
        low = POLICIES[key].min_days
        if days is not None and not (low <= days <= MAX_DAYS):
            raise ValueError(f"{key} must be between {low} and {MAX_DAYS} days, or empty to keep everything")


def _old(key: str, days: int):
    p = POLICIES[key]
    where = [p.at < datetime.now(timezone.utc) - timedelta(days=days)]
    if p.only:
        where += p.only()
    if p.keep_latest_per:
        where.append(p.model.id.not_in(select(func.max(p.model.id)).group_by(*p.keep_latest_per)))
    return where


def count(session: Session, periods: dict) -> dict[str, int]:
    """Dry run: how many rows these periods would remove now. Deletes nothing."""
    validate(periods)
    return {k: session.scalar(select(func.count()).select_from(POLICIES[k].model).where(*_old(k, d))) if d else 0
            for k, d in periods.items()}


def overview(session: Session) -> list[dict]:
    periods = read(session)
    out = []
    for key, p in POLICIES.items():
        rows, oldest = session.execute(select(func.count(), func.min(p.at)).select_from(p.model)).one()
        out.append({"key": key, "days": periods[key], "min_days": p.min_days, "max_days": MAX_DAYS,
                    "rows": rows, "oldest": oldest.isoformat() if oldest else None})
    return out


def write(session: Session, updates: dict) -> None:
    validate(updates)
    row = session.get(Setting, SETTING_KEY)
    if row is None:
        session.add(Setting(key=SETTING_KEY, value={k: v for k, v in updates.items() if v is not None}))
    else:
        row.value = {k: v for k, v in {**row.value, **updates}.items() if v is not None}
    session.commit()


def run() -> dict[str, int]:
    """Nightly clean-up. Logged as kind 'retention', and in the activity log when it removed anything."""
    sf = get_session_factory()
    with sf() as s:
        periods = {k: d for k, d in read(s).items() if d is not None}
    if not periods:
        return {}

    def job() -> dict[str, int]:
        validate(periods)  # a hand-edited setting cannot go below the minimum
        with sf() as s:  # all or nothing
            removed = {k: s.execute(delete(POLICIES[k].model).where(*_old(k, d)).execution_options(
                synchronize_session=False)).rowcount for k, d in periods.items()}
            s.commit()
        return removed

    removed = run_logged(sf, "retention", job)
    if any(removed.values()):
        log_activity(None, "retention_run", None, {k: n for k, n in removed.items() if n}, username="system")
    return removed
