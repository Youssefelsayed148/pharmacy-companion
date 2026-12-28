"""APScheduler: adaptive fast polling, backoff on errors, nightly reconciliation."""
import logging
from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler

from pathlib import Path

from app.appsettings import DEFAULT_REPORT_HOUR, read_settings
from app.config import Settings, settings
from app.db import get_session_factory
from app.features import enabled
from app.reports.daily import generate_daily_pdf
from app.sync import service

log = logging.getLogger("sync")
_state = {"last_started": None, "failures": 0}


def should_run(now: datetime, last_started: datetime | None, failures: int, s: Settings) -> bool:
    """Fast during opening hours, slow at night, and slower after consecutive failures."""
    interval = s.sync_poll_seconds if s.is_open(now) else s.sync_night_seconds
    if failures:
        interval = min(max(interval * 2**failures, interval), 300)
    return last_started is None or (now - last_started).total_seconds() >= interval


def _poll() -> None:
    now = datetime.now()
    if not should_run(now, _state["last_started"], _state["failures"], settings):
        return
    _state["last_started"] = now
    try:
        counts = service.run_delta()
        _state["failures"] = 0
        if any(counts.get(t) for t in ("item", "stock_level", "sale_line", "purchase_line")):
            _run_rules(["shortage", "stockout_risk"])
    except Exception:
        _state["failures"] += 1
        log.exception("delta sync failed (recorded in sync_run)")


def _run_rules(kinds: list[str] | None = None) -> None:
    try:
        service.run_rules(kinds)
    except Exception:
        log.exception("rules failed (recorded in sync_run)")


def _daily_report() -> None:
    if not enabled("reports"):
        return
    try:
        generate_daily_pdf(get_session_factory(), datetime.now().date(), Path(settings.reports_dir))
    except Exception:
        log.exception("daily report failed (recorded in report_run)")


def _automation() -> None:
    """Tasks from templates, then scheduled Telegram messages. Both can run again at any time without duplicates."""
    from app.automation import outbox, templates
    from app.notify import telegram
    for name, job in (("task_templates", templates.run_templates), ("telegram_outbox", outbox.run_outbox)):
        try:
            job(get_session_factory())
        except Exception as exc:
            log.exception("%s failed", name)
            telegram._log(get_session_factory(), name, "failed", None, type(exc).__name__)


def _report_hour() -> int:
    try:
        with get_session_factory()() as s:
            return int(read_settings(s)["report_hour"])
    except Exception:
        log.exception("could not read report_hour; using the default")
        return DEFAULT_REPORT_HOUR


def _backup() -> None:
    from app import backup
    try:
        backup.run_backup()
    except Exception:
        log.exception("backup failed (recorded in backup_run)")


def _retention() -> None:
    from app import retention
    try:
        retention.run()
    except Exception:
        log.exception("log clean-up failed (recorded in sync_run)")


def _nightly() -> None:
    try:
        service.run_reconcile()
    except Exception:
        log.exception("reconciliation failed (recorded in sync_run)")
    _run_rules()


def start_scheduler() -> BackgroundScheduler:
    sched = BackgroundScheduler()
    sched.add_job(_poll, "interval", seconds=settings.sync_poll_seconds,
                  max_instances=1, coalesce=True, id="poll")
    sched.add_job(_run_rules, "interval", hours=1, kwargs={"kinds": ["expiry", "dead_stock", "overstock"]},
                  max_instances=1, coalesce=True, id="rules_hourly")
    sched.add_job(_nightly, "cron", hour=settings.sync_reconcile_hour, minute=0,
                  max_instances=1, coalesce=True, id="reconcile")
    sched.add_job(_backup, "cron", hour=settings.backup_hour, minute=0, max_instances=1, coalesce=True, id="backup")
    # half an hour after the backup, so the last copy still holds what is removed
    sched.add_job(_retention, "cron", hour=settings.backup_hour, minute=30, max_instances=1, coalesce=True, id="retention")
    sched.add_job(_daily_report, "cron", hour=_report_hour(), minute=0,
                  max_instances=1, coalesce=True, id="daily_report")  # change of report_hour needs a restart
    sched.add_job(_automation, "interval", minutes=5, max_instances=1, coalesce=True, id="automation")
    sched.start()
    return sched
