"""User management. Owner only."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.auth import COOKIE, CurrentUser, _digest, check_password_rules, create_user, hash_password, log_activity, require
from app.db import get_session_factory
from app.models import AppSession, AppUser

router = APIRouter(dependencies=[Depends(require("owner"))])
Role = "^(owner|pharmacist|cashier)$"


class UserIn(BaseModel):
    username: str = Field(min_length=2, max_length=60, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str
    role: str = Field(pattern=Role)
    display_name: str | None = None


class UserPatch(BaseModel):
    role: str | None = Field(default=None, pattern=Role)
    active: bool | None = None
    display_name: str | None = None


class ResetIn(BaseModel):
    new_password: str


def _out(u: AppUser) -> dict:
    return {"id": u.id, "username": u.username, "display_name": u.display_name, "role": u.role, "active": u.active}


def _active_owners(s, excluding: int | None = None) -> int:
    q = select(func.count(AppUser.id)).where(AppUser.role == "owner", AppUser.active.is_(True))
    if excluding is not None:
        q = q.where(AppUser.id != excluding)
    return s.scalar(q)


@router.get("/users")
def users() -> list[dict]:
    with get_session_factory()() as s:
        return [_out(u) for u in s.scalars(select(AppUser).order_by(AppUser.username))]


@router.post("/users", status_code=201)
def add_user(body: UserIn, me: CurrentUser = Depends(require("owner"))) -> dict:
    try:
        uid = create_user(body.username, body.password, body.role, body.display_name)
    except IntegrityError:
        raise HTTPException(409, "that username is taken")
    log_activity(me, "user_created", body.username, {"role": body.role})
    return {"id": uid}


@router.post("/users/sign-out-all")
def sign_out_all(request: Request, me: CurrentUser = Depends(require("owner"))) -> dict:
    """End every session of every user, except the one that asks."""
    token = request.cookies.get(COOKIE)
    with get_session_factory()() as s:
        ended = s.execute(delete(AppSession).where(AppSession.token_hash != (_digest(token) if token else ""))).rowcount
        s.commit()
    log_activity(me, "signed_out_everyone", None, {"sessions": ended})
    return {"ended": ended}


@router.patch("/users/{user_id}")
def patch_user(user_id: int, body: UserPatch, me: CurrentUser = Depends(require("owner"))) -> dict:
    with get_session_factory()() as s:
        u = s.get(AppUser, user_id)
        if u is None:
            raise HTTPException(404, "user not found")
        new_role = body.role if body.role is not None else u.role
        new_active = body.active if body.active is not None else u.active
        if u.role == "owner" and u.active and (new_role != "owner" or not new_active) and _active_owners(s, user_id) == 0:
            raise HTTPException(409, "there must be at least one active owner")
        changes = {}
        if body.role is not None and body.role != u.role:
            changes["role"] = [u.role, body.role]
        if body.active is not None and body.active != u.active:
            changes["active"] = [u.active, body.active]
        u.role, u.active = new_role, new_active
        if body.display_name is not None:
            u.display_name = body.display_name
        if not new_active:
            s.execute(delete(AppSession).where(AppSession.user_id == user_id))
        s.commit()
        out = _out(u)
    if changes:
        log_activity(me, "user_changed", out["username"], changes)
    return out


@router.post("/users/{user_id}/password")
def reset_password(user_id: int, body: ResetIn, me: CurrentUser = Depends(require("owner"))) -> dict:
    check_password_rules(body.new_password)
    with get_session_factory()() as s:
        u = s.get(AppUser, user_id)
        if u is None:
            raise HTTPException(404, "user not found")
        u.password_hash = hash_password(body.new_password)
        s.execute(delete(AppSession).where(AppSession.user_id == user_id))
        s.commit()
        name = u.username
    log_activity(me, "password_reset", name)
    return {"ok": True}
