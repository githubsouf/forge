import pytest

from forge.llm import LLMError, MistralLLM, make_llm


def fake_post(response):
    sent = {}

    def post(self, body):
        sent.update(body)
        return response

    return post, sent


def test_mistral_complete_parses_reply(monkeypatch):
    post, sent = fake_post({
        "model": "mistral-large-2411",
        "choices": [{"message": {"content": '{"verdict": "approve"}'}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 120, "completion_tokens": 8},
    })
    monkeypatch.setattr(MistralLLM, "_post", post)
    r = MistralLLM(api_key="test-key").complete("sys", "hi", max_tokens=64000)
    assert r.text == '{"verdict": "approve"}'
    assert (r.input_tokens, r.output_tokens, r.model) == (120, 8, "mistral-large-2411")
    assert sent["response_format"] == {"type": "json_object"}
    assert sent["max_tokens"] == 32000  # clamped
    assert sent["messages"][0] == {"role": "system", "content": "sys"}


def test_mistral_truncation_is_an_error(monkeypatch):
    post, _ = fake_post({"choices": [{"message": {"content": "{"}, "finish_reason": "length"}]})
    monkeypatch.setattr(MistralLLM, "_post", post)
    with pytest.raises(LLMError, match="truncated"):
        MistralLLM(api_key="k").complete("s", "p")


def test_mistral_requires_key(monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    with pytest.raises(LLMError, match="MISTRAL_API_KEY"):
        MistralLLM()


def test_make_llm_autodetects_provider(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("MISTRAL_API_KEY", "k")
    llm = make_llm(None, None)
    assert isinstance(llm, MistralLLM) and llm.model == "mistral-medium-latest"
    monkeypatch.delenv("MISTRAL_API_KEY")
    with pytest.raises(LLMError, match="no LLM credentials"):
        make_llm(None, None)
