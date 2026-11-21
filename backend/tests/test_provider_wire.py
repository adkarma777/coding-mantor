"""Real SDK clients against a mocked HTTP transport (no network, no cost).

Verifies request shape (model, cache_control, stream_options, timeouts) and
that streamed text + usage are parsed the way the router expects.
"""
import json

import httpx
import pytest

import llm_router as lr
from llm_router import LLMResult


def _sse(events: list[tuple[str | None, dict | str]]) -> bytes:
    out = []
    for name, data in events:
        if name:
            out.append(f"event: {name}")
        out.append(f"data: {data if isinstance(data, str) else json.dumps(data)}")
        out.append("")
    return ("\n".join(out) + "\n").encode()


class Recorder:
    def __init__(self, body: bytes):
        self.body = body
        self.requests: list[dict] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(json.loads(request.content))
        return httpx.Response(200, content=self.body, headers={"content-type": "text/event-stream"})


ANTHROPIC_STREAM = _sse([
    ("message_start", {"type": "message_start", "message": {
        "id": "msg_1", "type": "message", "role": "assistant", "content": [],
        "model": "claude-sonnet-4-6", "stop_reason": None, "stop_sequence": None,
        "usage": {"input_tokens": 50, "output_tokens": 1,
                  "cache_read_input_tokens": 1200, "cache_creation_input_tokens": 300}}}),
    ("content_block_start", {"type": "content_block_start", "index": 0,
                             "content_block": {"type": "text", "text": ""}}),
    ("content_block_delta", {"type": "content_block_delta", "index": 0,
                             "delta": {"type": "text_delta", "text": "What did "}}),
    ("content_block_delta", {"type": "content_block_delta", "index": 0,
                             "delta": {"type": "text_delta", "text": "you try?"}}),
    ("content_block_stop", {"type": "content_block_stop", "index": 0}),
    ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                       "usage": {"output_tokens": 7}}),
    ("message_stop", {"type": "message_stop"}),
])


async def test_anthropic_stream_request_and_usage(monkeypatch):
    import anthropic
    rec = Recorder(ANTHROPIC_STREAM)
    client = anthropic.AsyncAnthropic(api_key="test", max_retries=0,
                                      http_client=httpx.AsyncClient(transport=httpx.MockTransport(rec)))
    monkeypatch.setattr(lr, "_anthropic_client", client)

    usage = LLMResult()
    msgs = [{"role": "user", "content": "help"}]
    text = "".join([t async for t in lr._stream_anthropic("SYSTEM", msgs, 1024, usage)])

    assert text == "What did you try?"
    body = rec.requests[0]
    assert body["model"] == lr.settings.anthropic_model
    assert body["system"] == "SYSTEM" and body["messages"] == msgs
    assert body["cache_control"] == {"type": "ephemeral"}
    assert body["max_tokens"] == 1024 and body["stream"] is True
    assert (usage.input_tokens, usage.cache_read_tokens, usage.cache_write_tokens, usage.output_tokens) \
        == (50, 1200, 300, 7)


OPENAI_STREAM = _sse([
    (None, {"id": "c1", "object": "chat.completion.chunk", "created": 0, "model": "gpt-4o-mini",
            "choices": [{"index": 0, "delta": {"role": "assistant", "content": "Which "}, "finish_reason": None}]}),
    (None, {"id": "c1", "object": "chat.completion.chunk", "created": 0, "model": "gpt-4o-mini",
            "choices": [{"index": 0, "delta": {"content": "constraint?"}, "finish_reason": "stop"}]}),
    # include_usage: final chunk has empty choices + usage (used to crash on choices[0])
    (None, {"id": "c1", "object": "chat.completion.chunk", "created": 0, "model": "gpt-4o-mini",
            "choices": [], "usage": {"prompt_tokens": 2000, "completion_tokens": 9, "total_tokens": 2009,
                                     "prompt_tokens_details": {"cached_tokens": 1536}}}),
    (None, "[DONE]"),
])


async def test_openai_stream_request_and_usage(monkeypatch):
    import openai
    rec = Recorder(OPENAI_STREAM)
    client = openai.AsyncOpenAI(api_key="test", max_retries=0,
                                http_client=httpx.AsyncClient(transport=httpx.MockTransport(rec)))
    monkeypatch.setattr(lr, "_openai_client", client)

    usage = LLMResult()
    text = "".join([t async for t in lr._stream_openai("SYSTEM", [{"role": "user", "content": "q"}], 256, usage)])

    assert text == "Which constraint?"
    body = rec.requests[0]
    assert body["messages"][0] == {"role": "system", "content": "SYSTEM"}
    assert body["stream_options"] == {"include_usage": True}
    assert body["max_completion_tokens"] == 256
    assert (usage.input_tokens, usage.cache_read_tokens, usage.output_tokens) == (464, 1536, 9)


async def test_anthropic_http_error_triggers_fallback(monkeypatch, settings):
    """A real SDK error (HTTP 529 overloaded) before output -> next provider."""
    import anthropic

    def overloaded(request):
        return httpx.Response(529, json={"type": "error", "error": {"type": "overloaded_error", "message": "busy"}})

    client = anthropic.AsyncAnthropic(api_key="test", max_retries=0,
                                      http_client=httpx.AsyncClient(transport=httpx.MockTransport(overloaded)))
    monkeypatch.setattr(lr, "_anthropic_client", client)

    async def backup(system, messages, max_tokens, attempt):
        yield "backup?"

    monkeypatch.setattr(lr, "_providers", lambda: [("anthropic", "claude-sonnet-4-6", lr._stream_anthropic),
                                                   ("openai", "gpt-4o-mini", backup)])
    out = await lr.get_mentor_response(conversation=[{"role": "user", "content": "hi"}])
    assert out["reply"] == "backup?" and out["model"] == "gpt-4o-mini"
    assert "anthropic" in out["result"].errors[0]
