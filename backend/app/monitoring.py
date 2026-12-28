"""One clear state per part of the installation, for the owner. Reads the existing logs only; contacts nobody.

state: ok | warning | failing | off.  code: why, translated by the screen (see `PART_CODES` in the docs)."""
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import backup, features
from app.automation import config as automation
from app.config import settings
from app.db import get_session_factory
from app.models import BackupRun, NotificationLog, OutboundMessage, ReportRun, SyncRun
from app.version import VERSION

DAILY_LATE = timedelta(hours=30)  # a daily job is late after this, as for backups
RULES_LATE = timedelta(hours=3)  # the rules run every hour
STUCK_AFTER = timedelta(hours=1)
RECENT = timedelta(hours=24)
AUTOMATION_JOBS = ("task_templates", "telegram_outbox")  # every 5 minutes; they log failures only
AUTOMATION_NOW = timedelta(minutes=11)
MESSAGES_SHOWN = timedelta(days=7)
GB = 1024**3
# Space for backups, in sizes of the last good backup, with a floor for the first ones.
SPACE_WARN, SPACE_FAIL = (10, 1 * GB), (2, GB // 4)
RANK = {"off": 0, "ok": 0, "warning": 1, "failing": 2}


def _part(name: str, state: str, code: str, at: datetime | None = None, error: str | None = None, **info) -> dict:
    return {"name": name, "state": state, "code": code, "at": at.isoformat() if at else None,
            "error": error[:500] if error else None, "info": info}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _runs(s: Session, kind: str) -> tuple[SyncRun | None, SyncRun | None]:
    """(latest finished run, latest good run) of one kind."""
    q = select(SyncRun).where(SyncRun.kind == kind).order_by(SyncRun.id.desc()).limit(1)
    return s.scalar(q.where(SyncRun.status != "running")), s.scalar(q.where(SyncRun.status == "ok"))


def _run_part(s: Session, name: str, kind: str, late_after: timedelta) -> dict:
    if not settings.sync_enabled:
        return _part(name, "off", "sync_off")
    last, good = _runs(s, kind)
    at = good.finished_at if good else None
    if last is not None and last.status == "failed":
        return _part(name, "failing", "failed", at, last.error)
    if good is None:
        return _part(name, "warning", "never")
    if _now() - good.finished_at > late_after:
        return _part(name, "warning", "late", at)
    return _part(name, "ok", "ok", at)


def _jobs(s: Session) -> dict:
    """Every other logged job, plus how often anything failed in the last day (also when it recovered)."""
    failed_24h = dict(s.execute(select(SyncRun.kind, func.count(SyncRun.id)).where(
        SyncRun.status == "failed", SyncRun.started_at > _now() - RECENT).group_by(SyncRun.kind)).all())
    automation_failed = list(s.scalars(select(NotificationLog).where(
        NotificationLog.kind.in_(AUTOMATION_JOBS), NotificationLog.status == "failed",
        NotificationLog.created_at > _now() - RECENT).order_by(NotificationLog.id.desc())))
    for r in automation_failed:
        failed_24h[r.kind] = failed_24h.get(r.kind, 0) + 1
    info = {"failed_24h": sum(failed_24h.values()), "failed_kinds": sorted(failed_24h)}
    latest = list(s.scalars(select(SyncRun).where(
        SyncRun.id.in_(select(func.max(SyncRun.id)).group_by(SyncRun.kind))).order_by(SyncRun.kind)))
    for r in latest:
        if r.status == "running" and _now() - r.started_at > STUCK_AFTER:  # e.g. the PC was switched off
            return _part("jobs", "failing", "stuck", r.started_at, None, job=r.kind, **info)
    for r in latest:
        if r.status == "failed" and r.kind not in ("delta", "reconcile"):  # those two have their own part
            return _part("jobs", "failing", "failed", r.finished_at, r.error, job=r.kind, **info)
    if automation_failed and _now() - automation_failed[0].created_at < AUTOMATION_NOW:
        return _part("jobs", "failing", "failed", None, automation_failed[0].error, job=automation_failed[0].kind, **info)
    rules = _run_part(s, "jobs", "rules", RULES_LATE)
    if rules["state"] == "ok" and failed_24h:
        return _part("jobs", "warning", "recovered", _runs(s, "rules")[1].finished_at, None, **info)
    return {**rules, "info": {**rules["info"], "job": "rules", **info}}


def _backups() -> dict:
    st = backup.status()
    state, code = {"ok": ("ok", "ok"), "late": ("warning", "late"), "failing": ("failing", "failed"),
                   "copy_failing": ("warning", "copy_failed"), "never": ("warning", "never")}[st["state"]]
    return {**_part("backups", state, code, None, st["last_error"]), "at": st["last_ok_at"]}


def _reports(s: Session) -> dict:
    if not features.enabled("reports", s):
        return _part("reports", "off", "module_off")
    q = select(ReportRun).order_by(ReportRun.id.desc()).limit(1)
    last = s.scalar(q.where(ReportRun.status != "running"))
    good = s.scalar(q.where(ReportRun.status == "ok"))
    at = good.finished_at if good else None
    if last is not None and last.status == "failed":
        return _part("reports", "failing", "failed", at, last.error)
    if good is None:
        return _part("reports", "warning", "never")
    if settings.sync_enabled and _now() - good.finished_at > DAILY_LATE:
        return _part("reports", "warning", "late", at)
    return _part("reports", "ok", "ok", at)


def _notifications(s: Session) -> dict:
    """Scheduled messages that failed or may not have arrived: of the last week, and the latest of each kind."""
    if not features.enabled("telegram", s):
        return _part("notifications", "off", "module_off")
    good_at = s.scalar(select(func.max(NotificationLog.created_at)).where(
        NotificationLog.status == "ok", NotificationLog.kind.like("telegram%")))
    latest = select(func.max(OutboundMessage.id)).group_by(OutboundMessage.key)
    open_ends = list(s.scalars(select(OutboundMessage).where(
        OutboundMessage.status.in_(("failed", "unknown")),
        or_(OutboundMessage.updated_at > _now() - MESSAGES_SHOWN, OutboundMessage.id.in_(latest))).order_by(OutboundMessage.id.desc())))
    failed, unknown = ([m for m in open_ends if m.status == state] for state in ("failed", "unknown"))
    info = {"messages_failed": len(failed), "messages_unknown": len(unknown)}
    if failed:
        return _part("notifications", "failing", "failed", good_at, failed[0].error, **info)
    by_hand = s.scalar(select(NotificationLog).where(  # "Send to Telegram"; scheduled attempts say "attempt" and are above
        NotificationLog.kind == "telegram_daily", func.coalesce(NotificationLog.detail, "").not_like("%, attempt %"))
        .order_by(NotificationLog.id.desc()).limit(1))
    if by_hand is not None and by_hand.status == "failed":
        return _part("notifications", "failing", "failed", good_at, by_hand.error, **info)
    if unknown:
        return _part("notifications", "warning", "unsure", good_at, unknown[0].error, **info)
    if good_at:
        return _part("notifications", "ok", "ok", good_at, None, **info)
    if not any(automation.read(s)["sends"].values()):
        return _part("notifications", "off", "sends_off")
    return _part("notifications", "warning", "never")


def space_state(free: int, last_backup: int) -> tuple[str, str]:
    def below(rule: tuple[int, int]) -> bool:
        return free < max(rule[0] * last_backup, rule[1])
    return ("failing", "no_space") if below(SPACE_FAIL) else ("warning", "low_space") if below(SPACE_WARN) else ("ok", "ok")


def _disk(s: Session) -> dict:
    """Free space where the backups are written, and on the second copy if one is set."""
    size = s.scalar(select(BackupRun.size_bytes).where(BackupRun.status == "ok").order_by(BackupRun.id.desc()).limit(1)) or 0
    folder = Path(settings.backups_dir)
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent  # not created before the first backup
    worst = None
    for place, path in (("main", folder), ("copy", Path(settings.backup_copy_dir) if settings.backup_copy_dir else None)):
        if path is None:
            continue
        try:
            free = shutil.disk_usage(path).free
            state, code = space_state(free, size)
            part = _part("disk", state, code, None, None, place=place, free_bytes=free, last_backup_bytes=size)
        except OSError as exc:
            part = _part("disk", "failing", "unreachable", None, type(exc).__name__, place=place)
        if worst is None or RANK[part["state"]] > RANK[worst["state"]]:
            worst = part
    return worst


def status() -> dict:
    checks = {
        "source": lambda s: _run_part(s, "source", "delta", timedelta(seconds=settings.late_after_seconds(datetime.now()))),
        "reconciliation": lambda s: _run_part(s, "reconciliation", "reconcile", DAILY_LATE),
        "jobs": _jobs, "backups": lambda s: _backups(), "reports": _reports, "notifications": _notifications, "disk": _disk,
    }
    parts = []
    for name, check in checks.items():
        try:
            with get_session_factory()() as s:
                parts.append(check(s))
        except Exception as exc:  # one broken check must not hide the others, and must not look fine
            parts.append(_part(name, "failing", "check_failed", None, type(exc).__name__))
    return {
        "state": max((p["state"] for p in parts), key=RANK.__getitem__) if any(RANK[p["state"]] for p in parts) else "ok",
        "checked_at": _now().isoformat(), "version": VERSION, "parts": parts,
        "plan": settings.product_plan or None,
        "ai_allowance": {"questions": settings.ai_max_daily_questions or None, "tokens": settings.ai_max_daily_tokens or None,
                         "monthly_tokens": settings.ai_max_monthly_tokens or None},
    }
