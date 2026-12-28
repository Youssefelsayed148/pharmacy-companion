"""Tasks for staff: typed in, made from a template, or confirmed from an assistant draft."""
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.api.alerts import _assignees
from app.auth import CurrentUser, Pharmacist, log_activity, require
from app.automation.config import TEMPLATES
from app.db import get_session_factory
from app.features import require_feature, states
from app.models import Task

router = APIRouter(dependencies=[Pharmacist, require_feature("tasks")])


class TaskIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)
    note: str | None = Field(default=None, max_length=2000)
    assignee: str | None = None
    due_on: date | None = None


class TaskPatch(BaseModel):
    assignee: str | None = None
    due_on: date | None = None


def task_dict(t: Task) -> dict:
    return {k: getattr(t, k) for k in ("id", "title", "note", "assignee", "due_on", "status", "source", "template", "data",
                                       "created_by", "created_at", "ended_by", "ended_at")}


def _check_assignee(s, assignee: str | None, user: CurrentUser) -> None:
    if assignee is not None and assignee not in {u["username"] for u in _assignees(s, user)}:
        raise HTTPException(422, "assignee must be an active pharmacist or owner")


@router.get("/tasks")
def list_tasks(status: Literal["open", "done", "cancelled"] = "open", assignee: str | None = None,
               limit: int = Query(200, ge=1, le=500)) -> list[dict]:
    """Open tasks by due date, the others newest first. Template tasks of a switched-off module are hidden."""
    with get_session_factory()() as s:
        st = states(s)
        hidden = [name for name, module in TEMPLATES.items() if not st[module]["enabled"]]
        q = select(Task).where(Task.status == status, Task.template.is_(None) | Task.template.not_in(hidden))
        if assignee:
            q = q.where(Task.assignee == assignee)
        q = q.order_by(*((Task.due_on.asc().nulls_last(), Task.id) if status == "open" else (Task.ended_at.desc(), Task.id.desc())))
        return [task_dict(t) for t in s.scalars(q.limit(limit))]


@router.post("/tasks", status_code=201)
def create_task(body: TaskIn, user: CurrentUser = Depends(require("pharmacist"))) -> dict:
    with get_session_factory()() as s:
        _check_assignee(s, body.assignee, user)
        task = Task(**body.model_dump(), status="open", source="manual", created_by=user.username)
        s.add(task)
        s.commit()
        out = task_dict(task)
    log_activity(user, "task_created", str(out["id"]), {"source": "manual"})
    return out


def _open_task(s, task_id: int) -> Task:
    task = s.get(Task, task_id, with_for_update=True)
    if task is None:
        raise HTTPException(404, "task not found")
    return task


@router.patch("/tasks/{task_id}")
def change_task(task_id: int, body: TaskPatch, user: CurrentUser = Depends(require("pharmacist"))) -> dict:
    """Assign it or move its due date. Only the fields you send change."""
    changes = {k: getattr(body, k) for k in body.model_fields_set}
    with get_session_factory()() as s:
        task = _open_task(s, task_id)
        if task.status != "open":
            raise HTTPException(409, f"the task is already {task.status}")
        _check_assignee(s, changes.get("assignee"), user)
        for key, value in changes.items():
            setattr(task, key, value)
        s.commit()
        out = task_dict(task)
    log_activity(user, "task_changed", str(task_id), {"fields": sorted(changes)})
    return out


@router.post("/tasks/{task_id}/{end}")
def end_task(task_id: int, end: Literal["done", "cancel"], user: CurrentUser = Depends(require("pharmacist"))) -> dict:
    status = {"done": "done", "cancel": "cancelled"}[end]
    with get_session_factory()() as s:
        task = _open_task(s, task_id)
        if task.status == status:
            return task_dict(task)
        if task.status != "open":
            raise HTTPException(409, f"the task is already {task.status}")
        task.status, task.ended_by, task.ended_at = status, user.username, datetime.now(timezone.utc)
        s.commit()
        out = task_dict(task)
    log_activity(user, f"task_{status}", str(task_id))
    return out
