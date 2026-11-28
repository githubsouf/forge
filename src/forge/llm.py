"""Thin LLM abstraction.

Agents depend on the ``LLM`` protocol, never on a vendor SDK directly. That
keeps every agent testable with ``FakeLLM`` (no network, no cost) and lets the
provider be swapped later without touching agent code.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

DEFAULT_MODEL = "claude-opus-5-5"


@dataclass
class LLMResponse:
    text: str
    model: str
    input_tokens: int
    output_tokens: int


class LLMError(RuntimeError):
    pass


class LLM(Protocol):
    model: str

    def complete(self, system: str, prompt: str, *, max_tokens: int = 32000) -> LLMResponse: ...


class AnthropicLLM:
    """Claude via the official ``anthropic`` SDK (install with ``pip install forge[llm]``).

    Uses streaming (long code outputs would otherwise risk HTTP timeouts) and
    enables server-side refusal fallbacks so a declined request is retried on a
    fallback model inside the same call.
    """

    def __init__(self, model: str = DEFAULT_MODEL, effort: str = "high"):
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover - depends on env
            raise LLMError("the 'anthropic' package is not installed: pip install 'forge[llm]'") from exc
        self._anthropic = anthropic
        self.client = anthropic.Anthropic()
        self.model = model
        self.effort = effort

    def complete(self, system: str, prompt: str, *, max_tokens: int = 32000) -> LLMResponse:  # pragma: no cover - network
        a = self._anthropic
        try:
            with self.client.beta.messages.stream(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={"effort": self.effort},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            ) as stream:
                msg = stream.get_final_message()
        except a.RateLimitError as exc:
            raise LLMError(f"rate limited: {exc.message}") from exc
        except a.APIStatusError as exc:
            raise LLMError(f"API error {exc.status_code}: {exc.message}") from exc
        except a.APIConnectionError as exc:
            raise LLMError(f"network error: {exc}") from exc

        if msg.stop_reason == "refusal":
            category = getattr(msg.stop_details, "category", None) if msg.stop_details else None
            raise LLMError(f"model refused the request (category={category})")
        if msg.stop_reason == "max_tokens":
            raise LLMError(f"response truncated at max_tokens={max_tokens}")
        text = "".join(b.text for b in msg.content if b.type == "text")
        return LLMResponse(text, msg.model, msg.usage.input_tokens, msg.usage.output_tokens)


class FakeLLM:
    """Deterministic stand-in for tests and dry runs.

    ``responder`` receives (system, prompt) and returns the reply text, so a
    test can script exactly what each agent "says".
    """

    model = "fake"

    def __init__(self, responder: Callable[[str, str], str]):
        self.responder = responder
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, prompt: str, *, max_tokens: int = 32000) -> LLMResponse:
        self.calls.append((system, prompt))
        text = self.responder(system, prompt)
        return LLMResponse(text, self.model, len(prompt) // 4, len(text) // 4)


_FENCE = re.compile(r"```(?:json)?\s*\n(.*?)\n```", re.DOTALL)


def extract_json(text: str) -> dict[str, Any]:
    """Pull the JSON object out of a model reply (fenced block or bare object)."""
    candidates = _FENCE.findall(text)
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start : end + 1])
    for c in candidates:
        try:
            value = json.loads(c)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    raise LLMError(f"no JSON object found in model reply: {text[:200]!r}")
