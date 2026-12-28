from fastapi import Depends
from app.auth import Cashier, CurrentUser, log_activity, require
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import appsettings
from app.db import get_session_factory

router = APIRouter()


class SettingsIn(BaseModel):
    currency: str | None = Field(default=None, max_length=10)
    daily_target: str | None = None
    owner_name: str | None = Field(default=None, max_length=100)
    pharmacy_name: str | None = Field(default=None, max_length=100)
    report_hour: int | None = Field(default=None, ge=0, le=23)
    # Per user per day; 0 = no cap. null puts the default back.
    assistant_daily_questions: int | None = Field(default=None, ge=0, le=10000)
    assistant_daily_tokens: int | None = Field(default=None, ge=0, le=50_000_000)
    # Planning values, in days. null puts the placeholder default back.
    rate_window_days: int | None = Field(default=None, ge=7, le=365)
    lead_time_days: int | None = Field(default=None, ge=0, le=365)
    cover_days: int | None = Field(default=None, ge=1, le=365)
    dead_stock_days: int | None = Field(default=None, ge=7, le=1095)
    overstock_days: int | None = Field(default=None, ge=14, le=1095)


@router.get("/settings", dependencies=[Cashier])
def get_settings() -> dict:
    with get_session_factory()() as s:
        return appsettings.read_settings(s)


@router.put("/settings")
def put_settings(body: SettingsIn, user: CurrentUser = Depends(require("owner"))) -> dict:
    """Partial update: only the fields you send change. Send null to clear one."""
    updates = {k: getattr(body, k) for k in body.model_fields_set}
    try:
        if "daily_target" in updates:
            target = appsettings.parse_target(updates["daily_target"])
            updates["daily_target"] = None if target is None else str(target)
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
