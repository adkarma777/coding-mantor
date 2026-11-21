"""LLM router: fallback semantics, usage capture, cost, message hygiene.

Provider SDK calls are replaced with fake async generators — no network, no cost.
"""
import pytest

import llm_router as lr
from llm_router import LLMResult


def _provider(chunks=(), fail_after=None, exc=RuntimeError("boom"), usage=None):
    """Fake provider stream: yields `chunks`, optionally raising after N chunks."""
    calls = []

    async def fn(system, messages, max_tokens, attempt: LLMResult):
        calls.append({"system": system, "messages": messages, "max_tokens": max_tokens})
        for i, c in enumerate(chunks):
            if fail_after is not None and i == fail_after:
                raise exc
            yield c
        if fail_after is not None and fail_after >= len(chunks):
            raise exc
        for k, v in (usage or {}).items():
            setattr(attempt, k, v)

    fn.calls = calls
    return fn


@pytest.fixture
def providers(monkeypatch):
    """Install fake providers: providers.set([("gemini", fn), ...])."""
    class P:
        def set(self, items):
            monkeypatch.setattr(lr, "_providers",
                                lambda: [(name, f"{name}-model", fn) for name, fn in items])
    return P()


async def _collect(**kw):
    events = [e async for e in lr.get_mentor_response_stream(conversation=[{"role": "user", "content": "hi"}], **kw)]
    text = "".join(e["chunk"] for e in events if not e["done"])
    return text, events[-1]["result"], events


async def test_first_provider_success(providers):
    a = _provider(["Hel", "lo?"], usage={"input_tokens": 10, "output_tokens": 3})
    b = _provider(["never"])
    providers.set([("gemini", a), ("anthropic", b)])
    text, result, events = await _collect()
    assert text == "Hello?"
    assert result.provider == "gemini" and result.model == "gemini-model"
    assert (result.input_tokens, result.output_tokens) == (10, 3)
    assert b.calls == []
    assert events[-1]["done"] is True and all(not e["done"] for e in events[:-1])


async def test_falls_back_when_first_fails_before_output(providers):
    a = _provider(["x"], fail_after=0)
    b = _provider(["from b?"])
    providers.set([("gemini", a), ("anthropic", b)])
    text, result, _ = await _collect()
    assert text == "from b?"
    assert result.provider == "anthropic"
    assert len(result.errors) == 1 and "gemini" in result.errors[0]
    assert not result.interrupted


async def test_falls_back_on_empty_response(providers):
    providers.set([("gemini", _provider([])), ("openai", _provider(["ok?"]))])
    text, result, _ = await _collect()
    assert text == "ok?" and result.provider == "openai"
    assert "empty response" in result.errors[0]


async def test_mid_stream_failure_does_not_restart_on_next_provider(providers):
    """Regression: previously the next provider restarted and duplicated text."""
    a = _provider(["Part one ", "part two"], fail_after=1)
    b = _provider(["SHOULD NOT APPEAR"])
    providers.set([("gemini", a), ("anthropic", b)])
    text, result, _ = await _collect()
    assert text.startswith("Part one ")
    assert "SHOULD NOT APPEAR" not in text
    assert lr.INTERRUPTED_NOTICE in text
    assert result.interrupted and result.reply == text
    assert b.calls == []


async def test_all_providers_fail_gives_demo_mode(providers):
    providers.set([("gemini", _provider(["x"], fail_after=0)),
                   ("anthropic", _provider(["x"], fail_after=0))])
    text, result, _ = await _collect(focused_problem="Q2: Two Sum")
    assert result.model == "demo-mode"
    assert "Q2: Two Sum" in text
    assert len(result.errors) == 2


async def test_no_providers_configured_gives_demo_mode(providers):
    providers.set([])
    text, result, _ = await _collect()
    assert result.model == "demo-mode" and "Demo mode" in text


async def test_blocking_api_matches_stream(providers):
    providers.set([("gemini", _provider(["a", "b?"]))])
    out = await lr.get_mentor_response(conversation=[{"role": "user", "content": "hi"}])
    assert out["reply"] == "ab?" and out["model"] == "gemini-model"
    assert isinstance(out["result"], LLMResult)


async def test_provider_receives_clean_messages_and_hint_prompt(providers):
    """DB rows carry id/model/created_at; provider APIs reject unknown keys."""
    a = _provider(["ok?"])
    providers.set([("anthropic", a)])
    conv = [
        {"id": "1", "role": "user", "content": "U1", "model": None, "created_at": "t"},
        {"id": "2", "role": "assistant", "content": "A1", "model": "x", "created_at": "t"},
        {"id": "3", "role": "user", "content": "U2", "model": None, "created_at": "t"},
    ]
    events = [e async for e in lr.get_mentor_response_stream(conversation=conv, hint_level=3)]
    sent = a.calls[0]
    assert all(set(m) == {"role", "content"} for m in sent["messages"])
    assert [m["content"] for m in sent["messages"]] == ["U1", "A1", "U2"]
    assert "HINT LEVEL: 3 of 3" in sent["system"]
    assert events[-1]["done"]


def test_provider_order_and_keys(monkeypatch):
    s = lr.settings
    monkeypatch.setattr(s, "llm_provider_order", "openai, anthropic,gemini,bogus")
    monkeypatch.setattr(s, "openai_api_key", "k")
    monkeypatch.setattr(s, "anthropic_api_key", "")
    monkeypatch.setattr(s, "gemini_api_key", "k")
    assert [p[0] for p in lr._providers()] == ["openai", "gemini"]


def test_cost_estimate():
    # claude-sonnet-4-6: $3 in, $15 out, $0.30 cache read, $3.75 cache write per MTok
    cost = lr.estimate_cost("claude-sonnet-4-6", 1_000_000, 100_000, 2_000_000, 0)
    assert cost == pytest.approx(3.0 + 1.5 + 0.6)
    assert lr.estimate_cost("unknown-model", 10**6, 10**6) == 0.0
    r = LLMResult(model="gpt-4o-mini", input_tokens=1_000_000)
    assert r.estimated_cost_usd == pytest.approx(0.15)


async def test_summary_returns_text_and_usage(providers):
    providers.set([("gemini", _provider(["  Summary sentence.  "], usage={"output_tokens": 5}))])
    text, result = await lr.summarize_conversation([{"role": "user", "content": "x"}])
    assert text == "Summary sentence."
    assert result.output_tokens == 5


async def test_summary_failure_returns_empty(providers):
    providers.set([("gemini", _provider(["half"], fail_after=1))])
    text, result = await lr.summarize_conversation([{"role": "user", "content": "x"}])
    assert text == "" and result.interrupted
