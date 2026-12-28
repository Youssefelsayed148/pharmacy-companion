"""Login, roles and the activity log.

Roles: cashier < pharmacist < owner. Passwords are hashed with argon2. A session is a random token in an
httponly cookie; only its SHA-256 is stored, so a database copy cannot be used to log in."""
import hashlib
import secrets
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request
from sqlalchemy import delete, func, select

from app.config import settings
from app.db import get_session_factory
from app.models import ActivityLog, AppSession, AppUser

COOKIE = "pc_session"
RANK = {"cashier": 1, "pharmacist": 2, "owner": 3}
MIN_PASSWORD = 10
MAX_FAILS, FAIL_WINDOW = 5, timedelta(minutes=15)
_hasher = PasswordHasher()
_DUMMY = _hasher.hash("not-a-real-password")  # so an unknown username costs the same time as a wrong password


@dataclass
class CurrentUser:
    id: int | None
    username: str
    role: str
    display_name: str | None = None


LOCAL = CurrentUser(None, "local", "owner", "Local (login switched off)")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(stored_hash, password)
    except (VerifyMismatchError, Exception):
        return False


def check_password_rules(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise HTTPException(422, f"password must be at least {MIN_PASSWORD} characters")


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    with get_session_factory()() as s:
        s.add(AppSession(token_hash=_digest(token), user_id=user_id,
                         expires_at=datetime.now(timezone.utc) + timedelta(hours=settings.session_hours)))
        s.execute(delete(AppSession).where(AppSession.expires_at < datetime.now(timezone.utc)))
        s.commit()
    return token


def destroy_session(token: str | None) -> None:
    if token:
        with get_session_factory()() as s:
            s.execute(delete(AppSession).where(AppSession.token_hash == _digest(token)))
            s.commit()


def current_user(request: Request) -> CurrentUser:
    """Read from the database on every request, so a disabled user or a changed role takes effect at once."""
    if not settings.auth_required:
        return LOCAL
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "not logged in")
    with get_session_factory()() as s:
        row = s.execute(select(AppUser, AppSession).join(AppSession, AppSession.user_id == AppUser.id).where(
            AppSession.token_hash == _digest(token), AppSession.expires_at > datetime.now(timezone.utc),
            AppUser.active.is_(True))).first()
    if row is None:
        raise HTTPException(401, "session expired")
    u = row[0]
    return CurrentUser(u.id, u.username, u.role, u.display_name)


def recheck(user: CurrentUser) -> None:
    """For work that takes a while: stop when the login was disabled or its role changed since it started."""
    if user.id is None:
        return
    with get_session_factory()() as s:
        now = s.get(AppUser, user.id)
    if now is None or not now.active:
        raise HTTPException(401, "this login was disabled")
    if now.role != user.role:
        raise HTTPException(403, "your role was changed; ask again")


def require(min_role: str):
    """Dependency: the caller must be logged in with at least this role."""
    def check(user: CurrentUser = Depends(current_user)) -> CurrentUser:
        if RANK[user.role] < RANK[min_role]:
            raise HTTPException(403, f"this needs the {min_role} role")
        return user
    return check


Cashier, Pharmacist, Owner = Depends(require("cashier")), Depends(require("pharmacist")), Depends(require("owner"))


def log_activity(user: CurrentUser | None, action: str, target: str | None = None, detail: dict | None = None,
                 username: str | None = None) -> None:
    with get_session_factory()() as s:
        s.add(ActivityLog(username=username or (user.username if user else None),
                          role=user.role if user else None, action=action, target=target, detail=detail))
        s.commit()


def too_many_failures(username: str) -> bool:
    since = datetime.now(timezone.utc) - FAIL_WINDOW
    with get_session_factory()() as s:
        n = s.scalar(select(func.count(ActivityLog.id)).where(
            ActivityLog.action == "login_failed", ActivityLog.username == username, ActivityLog.at > since))
        last_ok = s.scalar(select(func.max(ActivityLog.at)).where(
            ActivityLog.action == "login", ActivityLog.username == username))
        if last_ok and last_ok > since:  # a good login resets the count
            n = s.scalar(select(func.count(ActivityLog.id)).where(
                ActivityLog.action == "login_failed", ActivityLog.username == username, ActivityLog.at > last_ok))
    return (n or 0) >= MAX_FAILS


def too_many_from(address: str) -> bool:
    """Failed logins from one address over all usernames: stops somebody who tries many names. A good login does not
    reset it, or an attacker with one valid account could go on for ever."""
    if not settings.login_max_fails_per_address:
        return False
    with get_session_factory()() as s:
        n = s.scalar(select(func.count(ActivityLog.id)).where(
            ActivityLog.action == "login_failed", ActivityLog.at > datetime.now(timezone.utc) - FAIL_WINDOW,
            ActivityLog.detail["address"].astext == address))
    return n >= settings.login_max_fails_per_address


def authenticate(username: str, password: str) -> AppUser | None:
    with get_session_factory()() as s:
        user = s.scalars(select(AppUser).where(AppUser.username == username)).first()
        ok = verify_password(user.password_hash if user else _DUMMY, password)
        if user is None or not ok or not user.active:
            return None
        s.expunge(user)
        return user


def create_user(username: str, password: str, role: str, display_name: str | None = None) -> int:
    check_password_rules(password)
    with get_session_factory()() as s:
        u = AppUser(username=username.strip(), display_name=display_name, password_hash=hash_password(password),
                    role=role, active=True)
        s.add(u)
        s.commit()
        return u.id


def main(argv: list[str]) -> int:
    """python -m app.auth create-owner USERNAME [--password-env VAR]. The first owner is made here, never by default."""
    import getpass
    import os
    if len(argv) < 2 or argv[0] != "create-owner":
        print("usage: python -m app.auth create-owner USERNAME [--password-env VAR]")
        return 2
    username = argv[1]
    if "--password-env" in argv:
        password = os.environ.get(argv[argv.index("--password-env") + 1], "")
    else:
        password = getpass.getpass("Password: ")
        if getpass.getpass("Repeat: ") != password:
            print("Passwords differ.")
            return 1
    try:
        create_user(username, password, "owner")
    except HTTPException as exc:
        print(exc.detail)
        return 1
    print(f"Owner '{username}' created.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
