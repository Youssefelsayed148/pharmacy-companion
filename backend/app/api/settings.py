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


@router.get("/settings")
def get_settings() -> dict:
    with get_session_factory()() as s:
        return appsettings.read_settings(s)


@router.put("/settings")
def put_settings(body: SettingsIn) -> dict:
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
        return appsettings.read_settings(s)
