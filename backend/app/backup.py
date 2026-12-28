"""Scheduled backups of the companion database (custom-format pg_dump). Every run is logged in backup_run.

The database password is passed through PGPASSWORD, never on the command line. Dump files are mode 600.
Optional (Phase 7): BACKUP_AGE_RECIPIENT encrypts each dump with `age` (public key only; the matching private key is
kept offline by the owner), and BACKUP_COPY_DIR gets a second copy of every good dump (USB drive or network share)."""
import logging
import os
import re
import secrets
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
        raise RuntimeError(proc.stderr.strip()[-500:])


# ---- used by scripts/update.sh and scripts/update.ps1 ----

def _admin(url: str):
    """Connection to the server's maintenance database, for create, rename and drop."""
    import psycopg
    u = urlparse(url.replace("postgresql+psycopg://", "postgresql://"))
    return psycopg.connect(u._replace(path="/postgres").geturl(), autocommit=True)


def _sibling(url: str, name: str) -> str:
    """The same server and login, another database."""
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", name):
        raise RuntimeError(f"not a usable database name: {name}")
    return urlparse(url.replace("postgresql+psycopg://", "postgresql://"))._replace(path=f"/{name}").geturl()


def _contents(url: str) -> tuple[str | None, dict[str, int]]:
    """(schema revision, rows per table)."""
    import psycopg
    from psycopg import sql
    with psycopg.connect(url.replace("postgresql+psycopg://", "postgresql://")) as c:
        tables = [r[0] for r in c.execute("select table_name from information_schema.tables "
                                          "where table_schema='public' and table_type='BASE TABLE'")]
        rows = {t: c.execute(sql.SQL("select count(*) from {}").format(sql.Identifier(t))).fetchone()[0] for t in tables}
        rev = c.execute("select version_num from alembic_version").fetchone() if "alembic_version" in tables else None
    return (rev[0] if rev else None), rows


def restore_new(dump_file: str, name: str, live_url: str | None = None, identity_file: str | None = None) -> None:
    """Restore into a database made for it. Fails if that database exists; never touches the live one."""
    from psycopg import sql
    live = live_url or settings.database_url
    target = _sibling(live, name)
    with _admin(live) as c:
        c.execute(sql.SQL("create database {}").format(sql.Identifier(name)))
    try:
        restore(dump_file, target, live_url=live, identity_file=identity_file)
    except Exception:
        with _admin(live) as c:  # only the half-filled database made just above
            c.execute(sql.SQL("drop database {}").format(sql.Identifier(name)))
        raise


def verify(dump_file: str, live_url: str | None = None, identity_file: str | None = None) -> dict:
    """Prove that a dump can be used: restore it into a throwaway database and compare that with the live one."""
    from psycopg import sql
    live = live_url or settings.database_url
    name = f"verify_{datetime.now().strftime('%Y%m%d%H%M%S')}_{secrets.token_hex(3)}"
    restore_new(dump_file, name, live, identity_file)
    try:
        (rev, rows), (live_rev, live_rows) = _contents(_sibling(live, name)), _contents(live)
    finally:
        with _admin(live) as c:
            c.execute(sql.SQL("drop database {}").format(sql.Identifier(name)))
    if rev != live_rev or set(rows) != set(live_rows):
        raise RuntimeError("the backup does not have the same tables as the live database")
    empty = sorted(t for t in rows if live_rows[t] and not rows[t])
    if empty:
        raise RuntimeError(f"these tables are empty in the backup but not in the live database: {', '.join(empty)}")
    return {"revision": rev, "tables": len(rows), "rows": sum(rows.values())}


def swap(new: str, keep_as: str, live_url: str | None = None) -> None:
    """Put database `new` in the place of the live one. The live one is renamed to `keep_as`, never dropped.
    The backend must be stopped: PostgreSQL refuses to rename a database that is in use."""
    from psycopg import sql
    live = live_url or settings.database_url
    for name in (new, keep_as):
        _sibling(live, name)  # checks the name
    name = unquote(urlparse(live).path.lstrip("/"))
    rename = lambda a, b: sql.SQL("alter database {} rename to {}").format(sql.Identifier(a), sql.Identifier(b))  # noqa: E731
    with _admin(live) as c:
        c.execute(rename(name, keep_as))
        try:
            c.execute(rename(new, name))
        except Exception:
            c.execute(rename(keep_as, name))
            raise


def main(argv: list[str]) -> int:
    if argv[:1] == ["run"]:
        print(run_backup())
        return 0
    if argv[:1] == ["restore"] and len(argv) in (3, 4):
        restore(argv[1], argv[2], identity_file=argv[3] if len(argv) == 4 else None)
        print("Restored.")
        return 0
    if argv[:1] == ["verify"] and len(argv) in (2, 3):
        print("Backup verified:", verify(argv[1], identity_file=argv[2] if len(argv) == 3 else None))
        return 0
    if argv[:1] == ["restore-new"] and len(argv) in (3, 4):
        restore_new(argv[1], argv[2], identity_file=argv[3] if len(argv) == 4 else None)
        print(f"Restored into the new database {argv[2]}.")
        return 0
    if argv[:1] == ["swap"] and len(argv) == 3:
        swap(argv[1], argv[2])
        print(f"The database {argv[1]} is now live. The one it replaced is kept as {argv[2]}.")
        return 0
    if argv == ["revision"]:
        print(_contents(settings.database_url)[0] or "none")
        return 0
    print("usage: python -m app.backup run | restore DUMP_FILE EMPTY_DATABASE_URL [AGE_IDENTITY_FILE]\n"
          "       verify DUMP_FILE [AGE_IDENTITY_FILE] | restore-new DUMP_FILE NEW_DATABASE [AGE_IDENTITY_FILE]\n"
          "       swap NEW_DATABASE KEEP_LIVE_AS | revision")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
