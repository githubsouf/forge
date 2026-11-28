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


MISTRAL_DEFAULT_MODEL = "mistral-medium-latest"  # available on the free tier; large is not
MISTRAL_URL = "https://api.mistral.ai/v1/chat/completions"
MISTRAL_MAX_OUTPUT = 32000


class MistralLLM:
    """Mistral via its REST chat-completions API (stdlib only, no extra dependency).

    Reads the key from ``MISTRAL_API_KEY``. Uses JSON mode, since every FORGE
    agent replies with a single JSON object.
    """

    def __init__(self, model: str = MISTRAL_DEFAULT_MODEL, api_key: str | None = None, timeout_s: int = 600):
        import os

        self.api_key = api_key or os.environ.get("MISTRAL_API_KEY", "")
        if not self.api_key:
            raise LLMError("MISTRAL_API_KEY is not set")
        self.model = model
        self.timeout_s = timeout_s

    def _post(self, body: dict[str, Any]) -> dict[str, Any]:  # pragma: no cover - network
        import urllib.error
        import urllib.request

        req = urllib.request.Request(
            MISTRAL_URL,
            data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json",
                     "Accept": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:300]
            raise LLMError(f"Mistral API error {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise LLMError(f"network error: {exc.reason}") from exc

    def complete(self, system: str, prompt: str, *, max_tokens: int = 32000) -> LLMResponse:
        data = self._post({
            "model": self.model,
            "max_tokens": min(max_tokens, MISTRAL_MAX_OUTPUT),
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        })
        try:
            choice = data["choices"][0]
            text = choice["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"unexpected Mistral response: {str(data)[:200]}") from exc
        if choice.get("finish_reason") == "length":
            raise LLMError("response truncated (finish_reason=length)")
        if isinstance(text, list):  # content can come back as typed chunks
            text = "".join(c.get("text", "") for c in text if isinstance(c, dict))
        usage = data.get("usage") or {}
        return LLMResponse(text, data.get("model", self.model),
                           int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0)))


def make_llm(provider: str | None, model: str | None, effort: str = "high") -> LLM:
    """Pick a provider: explicit choice, else whichever API key is present (Anthropic first)."""
    import os

    if provider is None:
        if os.environ.get("ANTHROPIC_API_KEY"):
            provider = "anthropic"
        elif os.environ.get("MISTRAL_API_KEY"):
            provider = "mistral"
        else:
            raise LLMError("no LLM credentials: set ANTHROPIC_API_KEY or MISTRAL_API_KEY")
    if provider == "anthropic":
        return AnthropicLLM(model=model or DEFAULT_MODEL, effort=effort)
    if provider == "mistral":
        return MistralLLM(model=model or MISTRAL_DEFAULT_MODEL)
    raise LLMError(f"unknown provider {provider!r}")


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
