from fastapi import Depends
from app.auth import CurrentUser, log_activity, require
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import appsettings
from app.db import get_session_factory

router = APIRouter()


class SettingsIn(BaseModel):
    currency: str | None = Field(default=None, max_length=10)
    daily_target: str | None = None
    monthly_purchase_budget: str | None = None
    owner_name: str | None = Field(default=None, max_length=100)
    pharmacy_name: str | None = Field(default=None, max_length=100)
    report_hour: int | None = Field(default=None, ge=0, le=23)
    # Per user per day; 0 = no cap. null puts the default back.
    assistant_daily_questions: int | None = Field(default=None, ge=0, le=10000)
    assistant_daily_tokens: int | None = Field(default=None, ge=0, le=50_000_000)
    # Everyone together, per calendar month. null = no budget set.
    assistant_monthly_tokens: int | None = Field(default=None, ge=1, le=2_000_000_000)
    # Planning values, in days. null puts the placeholder default back.
    rate_window_days: int | None = Field(default=None, ge=7, le=365)
    lead_time_days: int | None = Field(default=None, ge=0, le=365)
    cover_days: int | None = Field(default=None, ge=1, le=365)
    dead_stock_days: int | None = Field(default=None, ge=7, le=1095)
    overstock_days: int | None = Field(default=None, ge=14, le=1095)
    on_order_days: int | None = Field(default=None, ge=1, le=365)


@router.get("/settings")
def get_settings(user: CurrentUser = Depends(require("cashier"))) -> dict:
    with get_session_factory()() as s:
        out = appsettings.read_settings(s)
    if user.role == "cashier":
        out["monthly_purchase_budget"] = None  # purchasing figures are not for the cashier
    return out


@router.put("/settings")
def put_settings(body: SettingsIn, user: CurrentUser = Depends(require("owner"))) -> dict:
    """Partial update: only the fields you send change. Send null to clear one."""
    updates = {k: getattr(body, k) for k in body.model_fields_set}
    try:
        for key in ("daily_target", "monthly_purchase_budget"):
            if key in updates:
                amount = appsettings.parse_target(updates[key], key)
                updates[key] = None if amount is None else str(amount)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    if updates.get("report_hour", 0) is None:
        updates["report_hour"] = None  # clear: back to the default hour
    with get_session_factory()() as s:
        appsettings.write_settings(s, updates)
        log_activity(user, "settings_changed", None, {"fields": sorted(updates)})
        result = appsettings.read_settings(s)
    if set(updates) & set(appsettings.PLANNING):
        from app.sync.service import run_rules
        run_rules()
    return result
