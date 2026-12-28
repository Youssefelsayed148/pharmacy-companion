"""The language-model service behind the assistant. Everything vendor-specific stays in this file.

A conversation is one question: `send()` asks the model for its next step, `add_results()` hands back what the
tools returned. Anthropic is the only provider."""
import logging
from dataclasses import dataclass, field
from typing import Literal, Protocol

import anthropic

from app.config import settings

log = logging.getLogger(__name__)
MAX_OUTPUT_TOKENS = 16000
TIMEOUT_SECONDS, MAX_RETRIES = 60.0, 2
FALLBACK_MODELS = ("claude-opus-5", "claude-fable-5", "claude-sonnet-5-5")  # prefixes that support server-side fallbacks


class ProviderError(Exception):
    """Safe to show: never holds a key or a request."""


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict


@dataclass
class Reply:
    kind: Literal["answer", "tools", "refused", "cut_off"]
    model: str  # the model that really answered
    tokens_in: int
    tokens_out: int
    text: str = ""
    calls: list[ToolCall] = field(default_factory=list)


class Conversation(Protocol):
    def send(self) -> Reply: ...
    def add_results(self, results: list[tuple[str, str, bool]]) -> None:
        """(call id, text, is_error) for every call of the last reply."""


def _tokens(usage) -> tuple[int, int]:
    """Everything read and written, including cached input and attempts that were declined before a fallback."""
    attempts = [i for i in usage.iterations or [] if i.type in ("message", "fallback_message")] or [usage]
    return (sum(u.input_tokens + (u.cache_creation_input_tokens or 0) + (u.cache_read_input_tokens or 0) for u in attempts),
            sum(u.output_tokens for u in attempts))


class AnthropicConversation:
    def __init__(self, system: str, tools: list[dict], messages: list[dict]):
        self._messages = list(messages)
        self._request = {"model": settings.anthropic_model, "max_tokens": MAX_OUTPUT_TOKENS, "system": system, "tools": tools}
        if settings.anthropic_model.startswith(FALLBACK_MODELS):  # a safety decline is re-run on another model
            allowed = [m.strip() for m in settings.anthropic_fallback_models.split(",") if m.strip()]
            self._request |= {"betas": ["server-side-fallback-2026-07-01"],
                              "fallbacks": [{"model": m} for m in allowed] if allowed else "default"}

    def send(self) -> Reply:
        try:
            client = anthropic.Anthropic(max_retries=MAX_RETRIES, timeout=TIMEOUT_SECONDS)  # key from ANTHROPIC_API_KEY
            resp = client.beta.messages.create(messages=self._messages, **self._request)
        except anthropic.APIStatusError as exc:
            log.warning("model service error %s", exc.status_code)
            raise ProviderError(f"model service error {exc.status_code}") from None
        except anthropic.APIConnectionError as exc:
            raise ProviderError(f"could not reach the model service: {type(exc).__name__}") from None
        except (anthropic.AnthropicError, TypeError) as exc:  # for example no key: the SDK fails before sending
            log.warning("model service is not set up: %s", type(exc).__name__)
            raise ProviderError("the model service is not set up") from None
        tokens_in, tokens_out = _tokens(resp.usage)
        reply = Reply("cut_off", str(resp.model), tokens_in, tokens_out)
        if resp.stop_reason == "refusal":
            reply.kind = "refused"
        elif resp.stop_reason == "tool_use":  # calls are complete only with this stop reason
            reply.kind = "tools"
            reply.calls = [ToolCall(b.id, b.name, b.input) for b in resp.content if b.type == "tool_use"]
            self._messages.append({"role": "assistant", "content": resp.content})
        elif resp.stop_reason in ("end_turn", "stop_sequence"):
            reply.kind = "answer"
            reply.text = "".join(b.text for b in resp.content if b.type == "text").strip()
        return reply

    def add_results(self, results: list[tuple[str, str, bool]]) -> None:
        self._messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": i, "content": text, "is_error": bad} for i, text, bad in results]})


def start(system: str, tools: list[dict], messages: list[dict]) -> Conversation:
    return AnthropicConversation(system, tools, messages)
