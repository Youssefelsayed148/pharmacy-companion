"""One-shot DEVELOPMENT bootstrap, run by the `bootstrap` service (Compose profile "dev").

FAKE data only. It is safe to run again: every step checks first and skips what is already done.
  1. load the fake legacy database, only if the companion database has no items yet
  2. run one delta sync and the alert rules
  3. create a first owner, only if no user exists yet
The owner password comes from DEV_OWNER_PASSWORD; if that is empty a random one is made and printed once
in this service's log (`docker compose logs bootstrap`). It is never written to a file.
"""
import os
import secrets
import subprocess
import sys

from sqlalchemy import func, select

from app.auth import create_user
from app.db import get_session_factory
from app.models import AppUser, Item


def step(text: str) -> None:
    print(f"\n== {text}", flush=True)


def run(*cmd: str) -> None:
    subprocess.run(cmd, check=True)


def main() -> int:
    if "fake_legacy" not in os.environ.get("LEGACY_ADMIN_URL", ""):
        print("Refusing to run: LEGACY_ADMIN_URL does not point at a fake_legacy database.")
        return 1
    sf = get_session_factory()

    with sf() as s:
        items = s.scalar(select(func.count(Item.id)))
        users = s.scalar(select(func.count(AppUser.id)))

    step("fake legacy data")
    if items:
        print(f"skipped: the companion database already has {items} items")
    else:
        run(sys.executable, "/fake_legacy/generate.py", "generate")

    step("sync and alerts")
    run(sys.executable, "-m", "app.sync", "delta")
    run(sys.executable, "-m", "app.sync", "rules")

    step("owner login")
    if users:
        print(f"skipped: {users} user(s) already exist")
    else:
        name = os.environ.get("DEV_OWNER_USERNAME") or "tester"
        password = os.environ.get("DEV_OWNER_PASSWORD") or ""
        generated = not password
        if generated:
            password = secrets.token_urlsafe(12)
        create_user(name, password, "owner")
        print(f"Owner '{name}' created.")
        if generated:
            print(f"Password (shown once, not saved anywhere): {password}")

    step("ready")
    print("Open http://localhost:" + os.environ.get("FRONTEND_PORT", "8080"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
