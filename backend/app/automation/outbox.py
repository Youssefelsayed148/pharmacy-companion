"""Scheduled Telegram messages: daily, weekly and monthly reports, and alerts.

One row per key and day. A failed send is tried again a few times with growing waits. A message that was sent, or that
may have been sent (the answer got lost), is never sent again by itself. Every attempt is written to notification_log."""
from collections.abc import Callable
from datetime import date, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from app import appsettings
from app.api.alerts import _visible
from app.api.orders import history
from app.automation import config
from app.config import settings
from app.features import states
from app.models import Alert, OutboundMessage
from app.notify import telegram
from app.reports.daily import build_daily, render_pdf
from app.reports.period import build_period, render_period_pdf

# Placeholders, to be agreed with the owner
RETRY_MINUTES = (5, 15, 60)  # so 4 attempts in all
CATCH_UP_DAYS = 3  # a weekly or monthly report still goes out this many days late, if the PC was off
GIVE_UP_AFTER = timedelta(days=2)
STUCK_AFTER = timedelta(minutes=10)
WEEK_ENDS_ON = 4  # Friday
ALERTS = ("alert:expired", "alert:running_out", "alert:late_orders")


def _switch(key: str) -> str:
    return "alerts" if key.startswith("alert:") else key


def due(now: datetime, report_hour: int, sends: dict[str, bool]) -> list[tuple[str, date]]:
    """(key, day) of the messages whose time has come. `day` is the last day the message covers."""
    today, out = now.date(), []
    if sends["daily"] and now.hour >= report_hour:
        out.append(("daily", today))
    week_end = today - timedelta(days=(today.weekday() - WEEK_ENDS_ON - 1) % 7 + 1)
    month_end = today.replace(day=1) - timedelta(days=1)
    for key, end in (("weekly", week_end), ("monthly", month_end)):
        late = (today - end).days
        if sends[key] and late <= CATCH_UP_DAYS and (late > 1 or now.hour >= report_hour):
            out.append((key, end))
    if sends["alerts"] and settings.is_open(now):
        out += [(key, today) for key in ALERTS]
    return out


def _alert_text(s, key: str) -> str | None:
    """None when there is nothing to report."""
    st = states(s)
    if key == "alert:late_orders":
        late = [o for o in history(limit=200) if o["state"] == "late"] if st["orders"]["enabled"] else []
        lines = [f"- order {o['id']}, {o['supplier_name'] or 'no supplier'}" for o in late[:5]]
        return "\n".join([f"Orders that are late: {len(late)}", *lines]) if late else None
    if key == "alert:expired":
        title, where = "Expired batches still in stock", (Alert.kind == "expiry", Alert.horizon == 0)
    else:
        title, where = "Items running out", (Alert.kind.in_(["shortage", "stockout_risk"]),)
    total = s.scalar(_visible(select(func.count()).where(*where)))
    top = s.scalars(_visible(select(Alert).where(*where)).order_by(Alert.value_at_risk.desc().nulls_last(), Alert.id).limit(5))
    return "\n".join([f"{title}: {total}", *(f"- {a.payload.get('item_name') or a.item_source_id}" for a in top)]) if total else None


def _parts(session_factory, key: str, day: date) -> list[Callable[[], None]]:
    """The Telegram calls that make up a message. Everything is worked out before the first one."""
    with session_factory() as s:
        name = appsettings.read_settings(s)["pharmacy_name"]
        if key == "daily":
            data = build_daily(s, day)
            text, pdf = telegram.format_daily_text(data, name), render_pdf(data, name)
            return [lambda: telegram.send_message(text), lambda: telegram.send_document(pdf, f"daily-{day}.pdf")]
        if key in ("weekly", "monthly"):
            data = build_period(s, "week" if key == "weekly" else "month", day)
            cur = f" {data['currency']}" if data["currency"] else ""
            caption = (f"{name or '[Pharmacy name]'} - {key} report {data['from']} to {data['to']}\n"
                       f"Net sales: {'unknown' if data['sales']['net'] is None else data['sales']['net'] + cur}"
                       + ("\nThe data for this period is not complete." if data["incomplete"] else ""))
            pdf = render_period_pdf(data, name)
            return [lambda: telegram.send_document(pdf, f"{key}-{day}.pdf", caption)]
        text = _alert_text(s, key)
        return [lambda: telegram.send_message(f"{name or '[Pharmacy name]'}\n{text}")] if text else []


def _attempt(session_factory, message_id: int, now: datetime) -> str | None:
    def save(**values) -> None:
        with session_factory() as s:
            s.execute(update(OutboundMessage).where(OutboundMessage.id == message_id).values(updated_at=now, **values))
            s.commit()

    with session_factory() as s:  # taken by one worker only, and marked before anything leaves this PC
        row = s.execute(update(OutboundMessage).where(OutboundMessage.id == message_id, OutboundMessage.status == "pending")
                        .values(status="sending", attempts=OutboundMessage.attempts + 1, updated_at=now)
                        .returning(OutboundMessage.key, OutboundMessage.day, OutboundMessage.attempts,
                                   OutboundMessage.parts_done)).one_or_none()
        s.commit()
    if row is None:
        return None
    key, day, attempt, done = row
    error, status = None, "sent"
    try:
        parts = _parts(session_factory, key, day)
    except Exception as exc:
        parts, status, error = [], "pending", telegram._scrub(f"{type(exc).__name__}: {exc}")
    if status == "sent" and not parts:
        save(status="skipped", error=None)
        return "skipped"
    for number, send in enumerate(parts, 1):
        if number <= done:
            continue
        try:
            send()
        except telegram.TelegramUncertain as exc:
            status, error = "unknown", str(exc)
            break
        except telegram.TelegramError as exc:
            status, error = "pending", str(exc)
            break
        save(parts_done=number)
    values = {}
    if status == "pending":
        if attempt > len(RETRY_MINUTES):
            status = "failed"
        else:
            values["next_attempt_at"] = now + timedelta(minutes=RETRY_MINUTES[attempt - 1])
    save(status=status, error=error and error[:2000], **values)
    telegram._log(session_factory, f"telegram_{key}", "ok" if status == "sent" else "failed",
                  f"{day}, attempt {attempt}", error and error[:2000])
    return status


def run_outbox(session_factory, now: datetime | None = None) -> dict[str, int]:
    """Queue what is due, then send what is waiting. Returns status -> number of messages handled."""
    now = (now or datetime.now()).astimezone()
    result: dict[str, int] = {}
    with session_factory() as s:
        if not states(s)["telegram"]["enabled"]:
            return result
        sends = config.read(s)["sends"]
        for key, day in due(now, int(appsettings.read_settings(s)["report_hour"]), sends):
            s.execute(insert(OutboundMessage).values(key=key, day=day, status="pending", attempts=0, parts_done=0,
                                                     next_attempt_at=now, queued_at=now, updated_at=now)
                      .on_conflict_do_nothing(constraint="uq_outbound_key_day"))
        # the program stopped in the middle of a send: it may have arrived
        s.execute(update(OutboundMessage).where(OutboundMessage.status == "sending", OutboundMessage.updated_at < now - STUCK_AFTER)
                  .values(status="unknown", error="stopped while sending", updated_at=now))
        s.execute(update(OutboundMessage).where(OutboundMessage.status == "pending", OutboundMessage.queued_at < now - GIVE_UP_AFTER)
                  .values(status="failed", error="too old to send", updated_at=now))
        s.commit()
        waiting = [(m.id, m.key) for m in s.scalars(select(OutboundMessage).where(
            OutboundMessage.status == "pending", OutboundMessage.next_attempt_at <= now).order_by(OutboundMessage.id))]
    for message_id, key in waiting:
        if sends[_switch(key)]:
            status = _attempt(session_factory, message_id, now)
            if status:
                result[status] = result.get(status, 0) + 1
    return result
