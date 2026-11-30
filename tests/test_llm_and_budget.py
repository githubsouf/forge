import pytest

from forge.budget import Budget, BudgetExceeded, cost_of
from forge.llm import LLMError, extract_json


def test_extract_json_from_fenced_block():
    assert extract_json('text\n```json\n{"a": 1}\n```\nmore') == {"a": 1}


def test_extract_json_bare_object():
    assert extract_json('Sure! {"verdict": "approve"} hope that helps') == {"verdict": "approve"}


def test_extract_json_failure():
    with pytest.raises(LLMError):
        extract_json("no json here")


def test_cost_of_opus():
    assert cost_of("claude-opus-5-5", 1_000_000, 1_000_000) == pytest.approx(24.0)


def test_budget_blocks_when_exhausted(store):
    b = Budget(store, daily_limit_usd=0.01)
    b.check()
    b.record(None, "architect", "claude-opus-5-5", 10_000, 1_000)  # $0.06
    assert b.spent_today() == pytest.approx(0.06)
    with pytest.raises(BudgetExceeded):
        b.check()


@pytest.mark.parametrize("model", ["mistral-medium-latest", "ministral-8b-latest", "ministral-8b-2512", "codestral-latest"])
def test_mistral_families_use_mistral_pricing(model):
    # Regression: "ministral-*" did not start with "mistral" and was billed at Opus prices.
    assert cost_of(model, 1_000_000, 1_000_000) == cost_of("mistral-medium-latest", 1_000_000, 1_000_000)
