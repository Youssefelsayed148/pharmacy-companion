"""Scheduled backups of the companion database (custom-format pg_dump). Every run is logged in backup_run.

The database password is passed through PGPASSWORD, never on the command line. Dump files are mode 600."""
import logging
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

from sqlalchemy import select

from app.config import settings
from app.db import get_session_factory
from app.models import BackupRun

log = logging.getLogger(__name__)
PREFIX = "companion-"
LATE_AFTER = timedelta(hours=30)


def _conn(url: str) -> tuple[list[str], dict]:
    u = urlparse(url.replace("postgresql+psycopg://", "postgresql://"))
    args = ["-h", u.hostname or "localhost", "-p", str(u.port or 5432), "-U", unquote(u.username or "")]
    env = {**os.environ}
    if u.password:
        env["PGPASSWORD"] = unquote(u.password)
    return args + [u.path.lstrip("/")], env


def run_backup(database_url: str | None = None, backups_dir: str | None = None, keep: int | None = None) -> dict:
    """Dump, prune old files, log the run. A failure is recorded and re-raised."""
    url = database_url or settings.database_url
    folder = Path(backups_dir or settings.backups_dir)
    keep = keep if keep is not None else settings.backup_keep_count
    sf = get_session_factory()
    with sf() as s:
        run = BackupRun(started_at=datetime.now(timezone.utc), status="running")
        s.add(run)
        s.commit()
        run_id = run.id
    name = f"{PREFIX}{datetime.now().strftime('%Y%m%d-%H%M%S')}-{run_id:06d}.dump"
    path = folder / name
    try:
        folder.mkdir(parents=True, exist_ok=True)
        args, env = _conn(url)
        db = args.pop()
        proc = subprocess.run(["pg_dump", "-Fc", "--no-owner", "-f", str(path), *args, db], env=env,
                              capture_output=True, text=True, timeout=1800)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip()[-500:] or f"pg_dump exited {proc.returncode}")
        os.chmod(path, 0o600)
        size = path.stat().st_size
        for old in sorted(folder.glob(f"{PREFIX}*.dump"))[:-keep] if keep > 0 else []:
            old.unlink()
    except Exception as exc:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass  # e.g. the folder itself is unusable; the failure below must still be recorded
        with sf() as s:
            r = s.get(BackupRun, run_id)
            r.status, r.finished_at, r.error = "failed", datetime.now(timezone.utc), f"{type(exc).__name__}: {exc}"[:2000]
            s.commit()
        raise
    with sf() as s:
        r = s.get(BackupRun, run_id)
        r.status, r.finished_at, r.file_name, r.size_bytes = "ok", datetime.now(timezone.utc), name, size
        s.commit()
    return {"file_name": name, "size_bytes": size}


def status() -> dict:
    """ok | late (no good backup for 30 h) | failing (last run failed) | never."""
    with get_session_factory()() as s:
        last = s.scalars(select(BackupRun).where(BackupRun.status != "running").order_by(BackupRun.id.desc())).first()
        last_ok = s.scalars(select(BackupRun).where(BackupRun.status == "ok").order_by(BackupRun.id.desc())).first()
    if last is None:
        state = "never"
    elif last.status == "failed":
        state = "failing"
    elif datetime.now(timezone.utc) - last_ok.finished_at > LATE_AFTER:
        state = "late"
    else:
        state = "ok"
    return {"state": state, "last_ok_at": last_ok.finished_at.isoformat() if last_ok else None,
            "last_error": last.error if last and last.status == "failed" else None}


def restore(dump_file: str, target_url: str, live_url: str | None = None) -> None:
    """Restore a dump into an EMPTY database. Refuses the live database and any database that has tables."""
    live = (live_url or settings.database_url).replace("postgresql+psycopg://", "postgresql://")
    target = target_url.replace("postgresql+psycopg://", "postgresql://")
    if urlparse(target).path == urlparse(live).path and urlparse(target).hostname == urlparse(live).hostname:
        raise RuntimeError("refusing to restore over the live database; restore into a new, empty database")
    import psycopg
    with psycopg.connect(target) as c:
        n = c.execute("select count(*) from information_schema.tables where table_schema='public'").fetchone()[0]
    if n:
        raise RuntimeError("the target database is not empty")
    args, env = _conn(target)
    db = args.pop()
    proc = subprocess.run(["pg_restore", "--no-owner", "-d", db, *args, dump_file], env=env,
                          capture_output=True, text=True, timeout=1800)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip()[-500:])


def main(argv: list[str]) -> int:
    if argv[:1] == ["run"]:
        print(run_backup())
        return 0
    if argv[:1] == ["restore"] and len(argv) == 3:
        restore(argv[1], argv[2])
        print("Restored.")
        return 0
    print("usage: python -m app.backup run | restore DUMP_FILE EMPTY_DATABASE_URL")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
