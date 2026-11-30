"""Spend tracking and hard daily limits for LLM calls.

Every LLM call is recorded as an ``llm.usage`` event with its token counts and
dollar cost. Before each call the orchestrator asks the Budget whether today's
spend is still under the cap; if not, the run stops cleanly instead of burning
money overnight.
"""

from __future__ import annotations

from datetime import UTC, datetime

from .store import Store

# USD per million tokens (input, output). Keep in sync with Anthropic pricing.
PRICING: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-fable-5-2": (8.00, 40.00),
    # Mistral: 0 on the free "Experiment" tier. Put real prices here if you move to a paid plan.
    "mistral-medium-latest": (0.0, 0.0),
    "fake": (0.0, 0.0),
}


# Every Mistral model family: "ministral-8b-2512" must not fall through to Opus pricing.
MISTRAL_FAMILIES = ("mistral", "ministral", "magistral", "codestral", "devstral", "pixtral", "voxtral")


class BudgetExceeded(RuntimeError):
    pass


def cost_of(model: str, input_tokens: int, output_tokens: int) -> float:
    if model.startswith(MISTRAL_FAMILIES):
        pin, pout = PRICING["mistral-medium-latest"]
    else:
        pin, pout = PRICING.get(model, PRICING["claude-opus-5-5"])  # unknown -> assume Opus
    return (input_tokens * pin + output_tokens * pout) / 1_000_000


class Budget:
    def __init__(self, store: Store, daily_limit_usd: float = 5.0):
        self.store = store
        self.daily_limit_usd = daily_limit_usd

    def spent_today(self) -> float:
        today = datetime.now(UTC).date().isoformat()
        return sum(
            float(ev.payload.get("cost_usd", 0.0))
            for ev in self.store.events()
            if ev.type == "llm.usage" and ev.ts.startswith(today)
        )

    def remaining(self) -> float:
        return max(0.0, self.daily_limit_usd - self.spent_today())

    def check(self) -> None:
        if self.spent_today() >= self.daily_limit_usd:
            raise BudgetExceeded(
                f"daily budget of ${self.daily_limit_usd:.2f} reached "
                f"(spent ${self.spent_today():.2f}); raise it with --budget or wait until tomorrow"
            )

    def record(self, task_id: str | None, agent: str, model: str, input_tokens: int, output_tokens: int) -> float:
        cost = cost_of(model, input_tokens, output_tokens)
        stream = f"task:{task_id}" if task_id else "system"
        self.store.append(
            stream,
            "llm.usage",
            {
                "agent": agent,
                "model": model,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cost_usd": round(cost, 6),
            },
        )
        return cost
