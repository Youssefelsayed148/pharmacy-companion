"""Scheduled backups of the companion database (custom-format pg_dump). Every run is logged in backup_run.

The database password is passed through PGPASSWORD, never on the command line. Dump files are mode 600.
Optional (Phase 7): BACKUP_AGE_RECIPIENT encrypts each dump with `age` (public key only; the matching private key is
kept offline by the owner), and BACKUP_COPY_DIR gets a second copy of every good dump (USB drive or network share)."""
import logging
import os
import shutil
import subprocess
import sys
import tempfile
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
SUFFIXES = (".dump", ".dump.age")


def _files(folder: Path) -> list[Path]:
    """Backup files in a folder, oldest first (the name starts with a sortable timestamp)."""
    return sorted(f for f in folder.glob(f"{PREFIX}*") if f.name.endswith(SUFFIXES))


def _prune(folder: Path, keep: int) -> None:
    if keep > 0:
        for old in _files(folder)[:-keep]:
            old.unlink()


def _private() -> None:
    os.umask(0o077)  # files made by the child process are readable by the owner only


def _dump(path: Path, args: list[str], env: dict, db: str, recipient: str) -> None:
    """pg_dump to `path`. With a recipient the dump is piped straight into age, so no plain copy touches the disk."""
    cmd = ["pg_dump", "-Fc", "--no-owner", *args, db]
    with tempfile.TemporaryFile() as err:
        if recipient:
            if not recipient.startswith("age1"):
                raise RuntimeError("BACKUP_AGE_RECIPIENT must be an age public key (starts with age1)")
            dump = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=err, preexec_fn=_private)
            enc = subprocess.Popen(["age", "-r", recipient, "-o", str(path)], stdin=dump.stdout, stderr=err,
                                   preexec_fn=_private)
            dump.stdout.close()
            codes = (dump.wait(timeout=1800), enc.wait(timeout=1800))
        else:
            plain = ["pg_dump", "-Fc", "--no-owner", "-f", str(path), *args, db]
            codes = (subprocess.run(plain, env=env, stderr=err, timeout=1800, preexec_fn=_private).returncode, 0)
        if any(codes):
            err.seek(0)
            raise RuntimeError(err.read().decode(errors="replace").strip()[-500:] or f"backup exited {codes}")


def _copy_out(path: Path, copy_dir: str, keep: int) -> str | None:
    """Second copy. Returns an error text, or None. A failure here never fails the backup itself."""
    try:
        dest = Path(copy_dir)
        dest.mkdir(parents=True, exist_ok=True)
        tmp = dest / (path.name + ".part")
        shutil.copyfile(path, tmp)
        os.chmod(tmp, 0o600)
        os.replace(tmp, dest / path.name)
        _prune(dest, keep)
    except Exception as exc:
        log.exception("second backup copy failed")
        return f"second copy failed: {type(exc).__name__}: {exc}"[:500]
    return None


def _conn(url: str) -> tuple[list[str], dict]:
    u = urlparse(url.replace("postgresql+psycopg://", "postgresql://"))
    args = ["-h", u.hostname or "localhost", "-p", str(u.port or 5432), "-U", unquote(u.username or "")]
    env = {**os.environ}
    if u.password:
        env["PGPASSWORD"] = unquote(u.password)
    return args + [u.path.lstrip("/")], env


def run_backup(database_url: str | None = None, backups_dir: str | None = None, keep: int | None = None,
               recipient: str | None = None, copy_dir: str | None = None) -> dict:
    """Dump, prune old files, log the run. A failure is recorded and re-raised."""
    url = database_url or settings.database_url
    folder = Path(backups_dir or settings.backups_dir)
    keep = keep if keep is not None else settings.backup_keep_count
    recipient = settings.backup_age_recipient if recipient is None else recipient
    copy_dir = settings.backup_copy_dir if copy_dir is None else copy_dir
    sf = get_session_factory()
    with sf() as s:
        run = BackupRun(started_at=datetime.now(timezone.utc), status="running")
        s.add(run)
        s.commit()
        run_id = run.id
    name = f"{PREFIX}{datetime.now().strftime('%Y%m%d-%H%M%S')}-{run_id:06d}.dump" + (".age" if recipient else "")
    path = folder / name
    copy_error = None
    try:
        folder.mkdir(parents=True, exist_ok=True)
        args, env = _conn(url)
        db = args.pop()
        _dump(path, args, env, db, recipient)
        os.chmod(path, 0o600)
        size = path.stat().st_size
        _prune(folder, keep)
        if copy_dir:
            copy_error = _copy_out(path, copy_dir, keep)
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
        r.error = copy_error  # a good dump whose second copy failed stays "ok" but carries the warning
        s.commit()
    return {"file_name": name, "size_bytes": size, "encrypted": bool(recipient), "copy_error": copy_error}


def status() -> dict:
    """ok | late (no good backup for 30 h) | failing (last run failed) | copy_failing (dump ok, second copy failed) | never."""
    with get_session_factory()() as s:
        last = s.scalars(select(BackupRun).where(BackupRun.status != "running").order_by(BackupRun.id.desc())).first()
        last_ok = s.scalars(select(BackupRun).where(BackupRun.status == "ok").order_by(BackupRun.id.desc())).first()
    if last is None:
        state = "never"
    elif last.status == "failed":
        state = "failing"
    elif datetime.now(timezone.utc) - last_ok.finished_at > LATE_AFTER:
        state = "late"
    elif last.error:
        state = "copy_failing"
    else:
        state = "ok"
    return {"state": state, "last_ok_at": last_ok.finished_at.isoformat() if last_ok else None,
            "last_error": last.error if last and last.error else None}


BENIGN_RESTORE_ERROR = 'unrecognized configuration parameter "transaction_timeout"'


def restore(dump_file: str, target_url: str, live_url: str | None = None, identity_file: str | None = None) -> None:
    """Restore a dump into an EMPTY database. Refuses the live database and any database that has tables.
    A .age file needs the owner's private key file (identity_file); it is decrypted into a private temp folder."""
    if dump_file.endswith(".age") and not identity_file:
        raise RuntimeError("this backup is encrypted: give the private key file (identity)")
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
    with tempfile.TemporaryDirectory() as tmp:  # removed afterwards, also on failure
        source = dump_file
        if dump_file.endswith(".age"):
            source = str(Path(tmp) / "plain.dump")
            dec = subprocess.run(["age", "-d", "-i", identity_file, "-o", source, dump_file],
                                 capture_output=True, text=True, timeout=1800, preexec_fn=_private)
            if dec.returncode != 0:
                raise RuntimeError("could not decrypt: " + dec.stderr.strip()[-300:])
        proc = subprocess.run(["pg_restore", "--no-owner", "-d", db, *args, source], env=env,
                              capture_output=True, text=True, timeout=1800)
    if proc.returncode != 0:
        # The image's pg_dump/pg_restore is version 17, the server is 16: the dump starts with
        # `SET transaction_timeout`, which a 16 server rejects. That one error is harmless; any other fails.
        errors = [line for line in proc.stderr.splitlines() if "error:" in line]
        if not errors or any(BENIGN_RESTORE_ERROR not in line for line in errors):
            raise RuntimeError(proc.stderr.strip()[-500:])


def main(argv: list[str]) -> int:
    if argv[:1] == ["run"]:
        print(run_backup())
        return 0
    if argv[:1] == ["restore"] and len(argv) in (3, 4):
        restore(argv[1], argv[2], identity_file=argv[3] if len(argv) == 4 else None)
        print("Restored.")
        return 0
    print("usage: python -m app.backup run | restore DUMP_FILE EMPTY_DATABASE_URL [AGE_IDENTITY_FILE]")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
