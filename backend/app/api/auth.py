from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import delete

from app.auth import (COOKIE, CurrentUser, authenticate, check_password_rules, create_session, current_user,
                      destroy_session, hash_password, log_activity, too_many_failures, too_many_from, verify_password)
from app.config import settings
from app.db import get_session_factory
from app.http_guard import client_address
from app.models import AppSession, AppUser

router = APIRouter()


class LoginIn(BaseModel):
    username: str
    password: str


class PasswordIn(BaseModel):
    current_password: str
    new_password: str


def _out(u: CurrentUser) -> dict:
    return {"username": u.username, "role": u.role, "display_name": u.display_name,
            "login_required": settings.auth_required}


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response) -> dict:
    name = body.username.strip()
    address = client_address(request)
    if too_many_from(address) or too_many_failures(name):
        raise HTTPException(429, "too many failed attempts; wait 15 minutes or ask the owner")
    user = authenticate(name, body.password)
    if user is None:
        log_activity(None, "login_failed", detail={"address": address}, username=name[:60])
        raise HTTPException(401, "wrong username or password")
    token = create_session(user.id)
    response.set_cookie(COOKIE, token, max_age=settings.session_hours * 3600, httponly=True,
                        samesite="lax", secure=settings.cookie_secure, path="/")
    cu = CurrentUser(user.id, user.username, user.role, user.display_name)
    log_activity(cu, "login")
    return _out(cu)


@router.post("/auth/logout")
def logout(request: Request, response: Response) -> dict:
    token = request.cookies.get(COOKIE)
    try:
        user = current_user(request)
        log_activity(user, "logout")
    except HTTPException:
        pass
    destroy_session(token)
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/auth/me")
def me(user: CurrentUser = Depends(current_user)) -> dict:
    return _out(user)


@router.post("/auth/password")
def change_password(body: PasswordIn, request: Request, user: CurrentUser = Depends(current_user)) -> dict:
    if user.id is None:
        raise HTTPException(409, "login is switched off")
    check_password_rules(body.new_password)
    with get_session_factory()() as s:
        row = s.get(AppUser, user.id)
        if not verify_password(row.password_hash, body.current_password):
            raise HTTPException(403, "current password is wrong")
        row.password_hash = hash_password(body.new_password)
        keep = request.cookies.get(COOKIE)
        from app.auth import _digest
        s.execute(delete(AppSession).where(AppSession.user_id == user.id,
                                           AppSession.token_hash != (_digest(keep) if keep else "")))
        s.commit()
    log_activity(user, "password_changed")
    return {"ok": True}
