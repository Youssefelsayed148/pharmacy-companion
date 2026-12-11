"""APScheduler: adaptive fast polling, backoff on errors, nightly reconciliation."""
import logging
from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler

from app.config import Settings, settings
from app.sync import service

log = logging.getLogger("sync")
_state = {"last_started": None, "failures": 0}


def should_run(now: datetime, last_started: datetime | None, failures: int, s: Settings) -> bool:
    """Fast during opening hours, slow at night, and slower after consecutive failures."""
    is_open = s.sync_open_hour <= now.hour < s.sync_close_hour
    interval = s.sync_poll_seconds if is_open else s.sync_night_seconds
    if failures:
        interval = min(max(interval * 2**failures, interval), 300)
    return last_started is None or (now - last_started).total_seconds() >= interval


def _poll() -> None:
    now = datetime.now()
    if not should_run(now, _state["last_started"], _state["failures"], settings):
        return
    _state["last_started"] = now
    try:
        service.run_delta()
        _state["failures"] = 0
    except Exception:
        _state["failures"] += 1
        log.exception("delta sync failed (recorded in sync_run)")


def _nightly() -> None:
    try:
        service.run_reconcile()
    except Exception:
        log.exception("reconciliation failed (recorded in sync_run)")


def start_scheduler() -> BackgroundScheduler:
    sched = BackgroundScheduler()
    sched.add_job(_poll, "interval", seconds=settings.sync_poll_seconds,
                  max_instances=1, coalesce=True, id="poll")
    sched.add_job(_nightly, "cron", hour=settings.sync_reconcile_hour, minute=0,
                  max_instances=1, coalesce=True, id="reconcile")
    sched.start()
    return sched
