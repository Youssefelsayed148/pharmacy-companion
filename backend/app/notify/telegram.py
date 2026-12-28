"""Telegram delivery (stdlib only). The bot token and chat id come from the environment.

The token is part of the request URL, so it is scrubbed from every error message and log line."""
import http.client
import json
import logging
import uuid
from datetime import date, datetime, timezone
from urllib import error, request

from app import appsettings
from app.config import settings
from app.models import NotificationLog
from app.reports.daily import KIND_LABEL, build_daily, render_pdf

log = logging.getLogger(__name__)
TIMEOUT = 15


class TelegramError(Exception):
    pass


class TelegramUncertain(TelegramError):
    """The request left this PC but no clear answer came back: the message may have arrived."""


def configured() -> bool:
    return bool(settings.telegram_bot_token and settings.telegram_chat_id)


def _scrub(text: str) -> str:
    tok = settings.telegram_bot_token
    return text.replace(tok, "[token]") if tok else text


def _call(method: str, data: bytes, content_type: str) -> dict:
    url = f"{settings.telegram_api_base.rstrip('/')}/bot{settings.telegram_bot_token}/{method}"
    req = request.Request(url, data=data, headers={"Content-Type": content_type}, method="POST")
    try:
        with request.urlopen(req, timeout=TIMEOUT) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except error.HTTPError as exc:
        detail = ""
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("description", "")
        except Exception:
            pass
        raise TelegramError(_scrub(f"HTTP {exc.code} {detail}".strip())) from None
    except error.URLError as exc:  # the connection or the upload failed, so Telegram did not get the whole request
        raise TelegramError(_scrub(f"could not reach Telegram: {exc}")) from None
    except (OSError, http.client.HTTPException, ValueError) as exc:  # while waiting for or reading the answer
        raise TelegramUncertain(_scrub(f"no clear answer from Telegram: {type(exc).__name__}")) from None
    if not body.get("ok"):
        raise TelegramError(_scrub(f"Telegram refused the request: {body.get('description', 'unknown')}"))
    return body


def send_message(text: str) -> None:
    payload = json.dumps({"chat_id": settings.telegram_chat_id, "text": text}).encode("utf-8")
    _call("sendMessage", payload, "application/json")


def send_document(content: bytes, filename: str, caption: str | None = None) -> None:
    boundary = uuid.uuid4().hex
    parts = [("chat_id", settings.telegram_chat_id)] + ([("caption", caption)] if caption else [])
    body = b""
    for name, value in parts:
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n').encode("utf-8")
    body += (f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="{filename}"\r\n'
             "Content-Type: application/pdf\r\n\r\n").encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("utf-8")
    _call("sendDocument", body, f"multipart/form-data; boundary={boundary}")


def format_daily_text(data: dict, pharmacy_name: str | None) -> str:
    """Plain-text daily summary. Uses only the figures in `data`; nothing is computed here."""
    cur = f" {data['currency']}" if data["currency"] else ""
    change = "no same-weekday figure last week" if data["change_pct"] is None else f"{data['change_pct']:+}% vs same weekday last week"
    lines = [f"{pharmacy_name or '[Pharmacy name]'} - daily report {data['date']}",
             f"Sales: {data['sales_total']}{cur} ({change})",
             f"Invoices: {data['invoices']}, lines: {data['lines']}"]
    if data["attention"]:
        lines.append("Needs attention:")
        for a in data["attention"]:
            value = f" - at risk {a['value_at_risk']}{cur}" if a["value_at_risk"] else ""
            lines.append(f"- {KIND_LABEL.get(a['kind'], a['kind'])}: {a['item_name']}{value}")
    else:
        lines.append("Nothing open.")
    return "\n".join(lines)


def _log(session_factory, kind: str, status: str, detail: str | None, error_text: str | None) -> None:
    with session_factory() as s:
        s.add(NotificationLog(kind=kind, status=status, detail=detail, error=error_text,
                              created_at=datetime.now(timezone.utc)))
        s.commit()


def send_daily(session_factory, day: date) -> dict:
    """Send the daily summary and PDF to the configured chat. Logged either way; failures are re-raised."""
    if not configured():
        raise TelegramError("Telegram is not configured (set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID)")
    try:
        with session_factory() as s:
            data = build_daily(s, day)
            name = appsettings.read_settings(s)["pharmacy_name"]
        send_message(format_daily_text(data, name))
        send_document(render_pdf(data, name), f"daily-{day.isoformat()}.pdf")
    except Exception as exc:
        _log(session_factory, "telegram_daily", "failed", day.isoformat(), _scrub(f"{type(exc).__name__}: {exc}")[:2000])
        raise
    _log(session_factory, "telegram_daily", "ok", day.isoformat(), None)
    return {"status": "ok", "date": day.isoformat()}
