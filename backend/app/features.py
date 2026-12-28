"""Module registry. A module is on only when the deployment allows it, the owner has not switched it off,
and the source provides the data it needs. "Off" means refused everywhere: API, jobs, search, export, AI."""
from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_session_factory
from app.mapping import MappingError, load_mapping
from app.models import Setting

SETTING_KEY = "features"
# name -> (source data needed, as "table" or "table.field"; other modules needed)
MODULES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "expiry": (("batch",), ()),
    "shortage": (("item.min_qty",), ()),
    "orders": ((), ("shortage",)),
    "price_comparison": (("purchase_line",), ("orders",)),
    "dead_stock": (("batch", "sale_line"), ()),
    "overstock": (("batch", "sale_line"), ()),
    "sales": (("sale_line",), ()),
    "reports": ((), ("sales",)),
    "closing": (("sale_line",), ()),
    "credit": ((), ()),
    "dues": ((), ()),
    "assistant": ((), ()),
    "ai_assistant": ((), ()),
    "telegram": ((), ("reports",)),
    "tasks": ((), ()),
}
# Proposed packaging (plan, section 8), not yet agreed: what the "core" plan includes. A module that is not listed
# here, also a future one, needs "professional".
CORE_PLAN = {"expiry", "shortage", "orders", "dead_stock", "sales", "reports", "assistant"}
DEFAULT_OFF = {"price_comparison"}  # on only after someone checked that costs are per the same unit
ALERT_KINDS = {"expiry": "expiry", "shortage": "shortage", "stockout_risk": "shortage",
               "dead_stock": "dead_stock", "overstock": "overstock"}  # alert kind -> module


def source_capabilities() -> set[str]:
    """Tables and table.fields the mapping provides. Empty when the mapping cannot be read."""
    try:
        mapping, _ = load_mapping(settings.mapping_path)
    except MappingError:
        return set()
    return set(mapping.tables) | {f"{t}.{f}" for t, tm in mapping.tables.items() for f in tm.columns}


def deployment_disabled() -> set[str]:
    """Blocked for this installation: by the installer, or not part of its plan. Hides and refuses, deletes nothing."""
    blocked = {x.strip() for x in settings.features_disabled.split(",") if x.strip()}
    return blocked | (set(MODULES) - CORE_PLAN if settings.product_plan == "core" else set())


def states(session: Session | None = None) -> dict[str, dict]:
    """name -> {enabled, reason}. reason: deployment | off | not_configured | source | needs:<module>."""
    if session is None:
        with get_session_factory()() as s:
            return states(s)
    row = session.get(Setting, SETTING_KEY)
    chosen = row.value if row else {}
    have, blocked = source_capabilities(), deployment_disabled()
    out: dict[str, dict] = {}
    for name, (data, needs) in MODULES.items():  # dependencies come before dependants in MODULES
        reason = None
        if name in blocked:
            reason = "deployment"
        elif not chosen.get(name, name not in DEFAULT_OFF):
            reason = "off"
        elif name == "ai_assistant" and not settings.ai_enabled:
            reason = "not_configured"
        elif name == "telegram" and not (settings.telegram_bot_token and settings.telegram_chat_id):
            reason = "not_configured"
        elif any(d not in have for d in data):
            reason = "source"
        else:
            reason = next((f"needs:{n}" for n in needs if not out[n]["enabled"]), None)
        out[name] = {"enabled": reason is None, "reason": reason}
    return out


def enabled(name: str, session: Session | None = None) -> bool:
    return states(session)[name]["enabled"]


def enabled_alert_kinds(session: Session | None = None) -> list[str]:
    st = states(session)
    return [kind for kind, module in ALERT_KINDS.items() if st[module]["enabled"]]


def refuse(name: str) -> None:
    if not enabled(name):
        raise HTTPException(404, f"the {name} feature is switched off")


def require_feature(name: str):
    """Route dependency."""
    def check() -> None:
        refuse(name)
    return Depends(check)
