"""Owner-editable settings (currency, daily target, names, report hour). Empty by default: nothing is assumed."""
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings as env
from app.models import Setting

PLANNING = ("rate_window_days", "lead_time_days", "cover_days", "dead_stock_days", "overstock_days", "on_order_days")
KEYS = ("currency", "daily_target", "owner_name", "pharmacy_name", "report_hour", "monthly_purchase_budget",
        "assistant_daily_questions", "assistant_daily_tokens", "assistant_monthly_tokens", *PLANNING)
DEFAULT_REPORT_HOUR = 21


def read_settings(session: Session) -> dict:
    out = {"currency": None, "daily_target": None, "owner_name": None, "pharmacy_name": None,
           "report_hour": DEFAULT_REPORT_HOUR, "monthly_purchase_budget": None,
           "assistant_daily_questions": env.assistant_daily_questions,
           "assistant_daily_tokens": env.assistant_daily_tokens,
           "assistant_monthly_tokens": None}  # None: no budget set
    from app.rules.common import DEFAULTS
    out |= {k: DEFAULTS[k] for k in PLANNING}
    for row in session.scalars(select(Setting).where(Setting.key.in_(KEYS))):
        out[row.key] = row.value
    for key, ceiling in (("assistant_daily_questions", env.ai_max_daily_questions),
                         ("assistant_daily_tokens", env.ai_max_daily_tokens)):
        if ceiling:  # the installation's allowance wins; the owner's 0 means "no limit of my own"
            out[key] = min(out[key] or ceiling, ceiling)
    if env.ai_max_monthly_tokens:
        own = out["assistant_monthly_tokens"]  # None = no limit of the owner's own
        out["assistant_monthly_tokens"] = env.ai_max_monthly_tokens if own is None else min(own, env.ai_max_monthly_tokens)
    return out


def write_settings(session: Session, updates: dict) -> None:
    """None clears a setting (the row is deleted, so the default applies again)."""
    for key, value in updates.items():
        row = session.get(Setting, key)
        if value is None:
            if row is not None:
                session.delete(row)
        elif row is None:
            session.add(Setting(key=key, value=value))
        else:
            row.value = value
    session.commit()


def parse_target(value: str | None, name: str = "daily_target") -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        d = Decimal(str(value))
    except InvalidOperation:
        raise ValueError(f"{name} must be a number")
    if not d.is_finite() or d < 0:
        raise ValueError(f"{name} must be 0 or more")
    return d
