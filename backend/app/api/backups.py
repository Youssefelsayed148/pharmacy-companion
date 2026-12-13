from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app import backup
from app.auth import CurrentUser, log_activity, require
from app.db import get_session_factory
from app.models import BackupRun

router = APIRouter()


@router.get("/backups/status")
def backup_status(_: CurrentUser = Depends(require("pharmacist"))) -> dict:
    return backup.status()


@router.get("/backups")
def backups(limit: int = 30, _: CurrentUser = Depends(require("owner"))) -> list[dict]:
    with get_session_factory()() as s:
        return [{"id": b.id, "started_at": b.started_at.isoformat(), "status": b.status, "file_name": b.file_name,
                 "size_bytes": b.size_bytes, "error": b.error}
                for b in s.scalars(select(BackupRun).order_by(BackupRun.id.desc()).limit(min(limit, 100)))]


@router.post("/backups/run")
def run_now(me: CurrentUser = Depends(require("owner"))) -> dict:
    try:
        result = backup.run_backup()
    except Exception as exc:
        log_activity(me, "backup_failed")
        raise HTTPException(502, f"backup failed: {str(exc)[:300]}")
    log_activity(me, "backup_run", result["file_name"])
    return result
