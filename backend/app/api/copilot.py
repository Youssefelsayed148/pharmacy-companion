"""Assistant drafts (a person decides) and assistant usage (owner)."""
from collections import Counter
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select

from app import appsettings
from app.auth import CurrentUser, Owner, log_activity, require
from app.db import get_session_factory
from app.features import refuse, require_feature
from app.models import AssistantDraft, AssistantRun, OrderDraft, Task

router = APIRouter()
DraftUser = Depends(require("pharmacist"))


def _mine(s, draft_id: int, user: CurrentUser) -> AssistantDraft:
    draft = s.get(AssistantDraft, draft_id, with_for_update=True)
    if draft is None or draft.created_by != user.username:
        raise HTTPException(404, "draft not found")
    return draft


@router.get("/assistant/drafts", dependencies=[require_feature("assistant")])
def list_drafts(user: CurrentUser = DraftUser) -> list[dict]:
    """The person's own drafts that wait for a decision. An order draft is confirmed with POST /orders/approve; once
    an order with its request_id exists it is no longer a draft."""
    with get_session_factory()() as s:
        rows = list(s.scalars(select(AssistantDraft).where(
            AssistantDraft.created_by == user.username, AssistantDraft.status == "draft").order_by(AssistantDraft.id.desc()).limit(50)))
        used = set(s.scalars(select(OrderDraft.request_id).where(
            OrderDraft.request_id.in_([d.content["request_id"] for d in rows if d.kind == "order"]))))
        return [{"id": d.id, "kind": d.kind, "content": d.content, "unverified_numbers": d.unverified or [],
                 "created_at": d.created_at} for d in rows if d.content.get("request_id") not in used]


class ConfirmIn(BaseModel):
    content: dict  # exactly what the person saw


@router.post("/assistant/drafts/{draft_id}/confirm", dependencies=[require_feature("assistant")])
def confirm_draft(draft_id: int, body: ConfirmIn, user: CurrentUser = DraftUser) -> dict:
    """Make the task. The content must be the stored one, so nobody confirms something they did not see."""
    refuse("tasks")
    with get_session_factory()() as s:
        draft = _mine(s, draft_id, user)
        if draft.kind != "task":
            raise HTTPException(409, "an order draft is approved with POST /orders/approve")
        if body.content != draft.content:
            raise HTTPException(409, "the draft is not what you saw: reload and check it again")
        key = f"draft:{draft_id}"
        if draft.status == "dismissed":
            raise HTTPException(409, "the draft was dismissed")
        if draft.status == "confirmed":
            return {"task_id": s.scalar(select(Task.id).where(Task.dedupe_key == key))}
        due_on = draft.content["due_on"]
        task = Task(title=draft.content["title"], note=draft.content["note"], due_on=date.fromisoformat(due_on) if due_on else None,
                    status="open", source="assistant", dedupe_key=key, created_by=user.username)
        s.add(task)
        draft.status, draft.decided_at = "confirmed", datetime.now(timezone.utc)
        s.commit()
        task_id = task.id
    log_activity(user, "task_created", str(task_id), {"source": "assistant", "draft_id": draft_id})
    return {"task_id": task_id}


@router.post("/assistant/drafts/{draft_id}/dismiss", dependencies=[require_feature("assistant")])
def dismiss_draft(draft_id: int, user: CurrentUser = DraftUser) -> dict:
    with get_session_factory()() as s:
        draft = _mine(s, draft_id, user)
        if draft.status == "confirmed":
            raise HTTPException(409, "the draft was already confirmed")
        draft.status, draft.decided_at = "dismissed", datetime.now(timezone.utc)
        s.commit()
    log_activity(user, "draft_dismissed", str(draft_id))
    return {"id": draft_id, "status": "dismissed"}


@router.get("/assistant/usage", dependencies=[Owner])
def usage(month: str | None = Query(None, pattern=r"^20\d{2}-(0[1-9]|1[0-2])$")) -> dict:
    """Free-text assistant use in one month (default this one). Tokens only: the companion does not know prices."""
    first = date.fromisoformat(f"{month}-01") if month else date.today().replace(day=1)
    following = date(first.year + first.month // 12, first.month % 12 + 1, 1)
    start, end = (datetime.combine(d, datetime.min.time()).astimezone() for d in (first, following))
    with get_session_factory()() as s:
        budget = appsettings.read_settings(s)["assistant_monthly_tokens"]
        runs = s.execute(select(AssistantRun.username, AssistantRun.model, AssistantRun.status, AssistantRun.tools_used,
                                AssistantRun.input_tokens, AssistantRun.output_tokens, AssistantRun.unverified).where(
            AssistantRun.asked_at >= start, AssistantRun.asked_at < end)).all()
    people: dict[str, dict] = {}
    models: dict[str, dict] = {}
    tools: dict[str, dict] = {}
    for r in runs:
        for group, name in ((people, r.username or "?"), (models, r.model)):
            if name:
                row = group.setdefault(name, {"name": name, "questions": 0, "tokens": 0})
                row["questions"] += 1
                row["tokens"] += (r.input_tokens or 0) + (r.output_tokens or 0)
        for t in r.tools_used:
            row = tools.setdefault(t["name"], {"name": t["name"], "calls": 0, "refused_or_failed": 0})
            row["calls"] += 1
            row["refused_or_failed"] += bool(t.get("error"))
    tokens_in, tokens_out = (sum(getattr(r, k) or 0 for r in runs) for k in ("input_tokens", "output_tokens"))
    return {"month": first.isoformat()[:7], "budget_tokens": budget, "input_tokens": tokens_in, "output_tokens": tokens_out,
            "tokens": tokens_in + tokens_out, "questions": len(runs), "by_status": dict(Counter(r.status for r in runs)),
            "answers_with_unverified_numbers": sum(bool(r.unverified) for r in runs),
            "people": sorted(people.values(), key=lambda x: -x["tokens"]), "models": sorted(models.values(), key=lambda x: -x["tokens"]),
            "tools": sorted(tools.values(), key=lambda x: -x["calls"])}
