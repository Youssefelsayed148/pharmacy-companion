"""Free-text questions in Arabic or English, answered by Claude through the fixed read-only tools.

Every question is logged to assistant_run with the tools that ran. The model only sees tool results."""
import logging
from datetime import date

import anthropic

from app.assistant.tools import run_tool, tool_defs
from app.config import settings
from app.db import get_session_factory
from app.models import AssistantRun

log = logging.getLogger(__name__)
MAX_TURNS = 6
MAX_HISTORY = 6
FALLBACK_MODELS = ("claude-opus-5", "claude-fable-5", "claude-sonnet-5-5")  # prefixes that support server-side fallbacks

SYSTEM = """You are the assistant inside a pharmacy dashboard. You answer questions about the pharmacy's stock, expiry, \
orders, sales, customer credit totals and supplier dues.

Rules:
- Answer in the language of the question (Arabic or English).
- Use ONLY numbers returned by your tools. Never estimate, guess or invent a figure. If a tool does not give the \
answer, say that you do not have it.
- No currency is assumed: write amounts as plain numbers unless a tool names a currency.
- You are read-only. You cannot change anything; if asked to, say it is done in the screens.
- Keep answers short and plain, with the key figures first. Mention which figures came from which topic \
(for example expiry or supplier dues) when it helps the reader check them.
- Today is {today}."""


class AssistantError(Exception):
    pass


def _client() -> anthropic.Anthropic:
    return anthropic.Anthropic(max_retries=2, timeout=60.0)  # key from ANTHROPIC_API_KEY


def _history(history: list[dict]) -> list[dict]:
    out = []
    for m in history[-MAX_HISTORY:]:
        if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str) and m["content"].strip():
            out.append({"role": m["role"], "content": m["content"][:2000]})
    while out and out[0]["role"] != "user":
        out.pop(0)
    return out


def ask(question: str, history: list[dict] | None = None, username: str | None = None) -> dict:
    model = settings.anthropic_model
    messages = _history(history or []) + [{"role": "user", "content": question}]
    tools_used: list[dict] = []
    tokens_in = tokens_out = 0
    status, answer, err = "ok", None, None
    extra = {}
    if model.startswith(FALLBACK_MODELS):  # a safety decline is re-run on a fallback model by the server
        extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    try:
        client = _client()
        for _ in range(MAX_TURNS):
            resp = client.beta.messages.create(
                model=model, max_tokens=16000, system=SYSTEM.format(today=date.today().isoformat()),
                tools=tool_defs(), messages=messages, **extra)
            tokens_in += resp.usage.input_tokens
            tokens_out += resp.usage.output_tokens
            if resp.stop_reason == "refusal":
                status, answer = "refused", "I can't answer that."
                break
            if resp.stop_reason == "max_tokens":
                raise AssistantError("the answer was cut off; try a shorter question")
            calls = [b for b in resp.content if b.type == "tool_use"]
            if not calls:
                answer = "".join(b.text for b in resp.content if b.type == "text").strip()
                break
            messages.append({"role": "assistant", "content": resp.content})
            results = []
            for c in calls:
                text, is_error = run_tool(c.name, c.input)
                tools_used.append({"name": c.name, "input": c.input, "error": is_error})
                results.append({"type": "tool_result", "tool_use_id": c.id, "content": text, "is_error": is_error})
            messages.append({"role": "user", "content": results})
        else:
            raise AssistantError("too many steps; try a simpler question")
        if not answer and status == "ok":
            raise AssistantError("the model returned no text")
    except AssistantError as exc:
        status, err = "failed", str(exc)
    except anthropic.APIConnectionError as exc:
        status, err = "failed", f"could not reach the model service: {type(exc).__name__}"
    except anthropic.APIStatusError as exc:
        status, err = "failed", f"model service error {exc.status_code}"
        log.exception("assistant call failed")
    finally:
        with get_session_factory()() as s:
            s.add(AssistantRun(question=question[:4000], answer=answer, tools_used=tools_used, status=status,
                               error=err, model=model, input_tokens=tokens_in, output_tokens=tokens_out, username=username))
            s.commit()
    if status == "failed":
        raise AssistantError(err)
    return {"answer": answer, "tools_used": [{"name": t["name"], "input": t["input"]} for t in tools_used],
            "refused": status == "refused"}
