from tests.conftest import bearer


def _chat(client, sub="rl_user", stream=False):
    ep = "/api/chat/stream" if stream else "/api/chat"
    return client.post(ep, json={"session_id": f"s_{sub}", "message": "hi"}, headers=bearer(sub))


def test_chat_per_minute_limit(client, settings, monkeypatch, fake_llm):
    monkeypatch.setattr(settings, "rate_limit_chat_per_minute", 3)
    codes = [_chat(client).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


def test_429_has_retry_after_and_detail(client, settings, monkeypatch, fake_llm):
    monkeypatch.setattr(settings, "rate_limit_chat_per_minute", 1)
    _chat(client)
    r = _chat(client)
    assert r.status_code == 429
    assert 0 < int(r.headers["retry-after"]) <= 60
    assert "slow down" in r.json()["detail"].lower()


def test_limits_are_per_user(client, settings, monkeypatch, fake_llm):
    monkeypatch.setattr(settings, "rate_limit_chat_per_minute", 1)
    assert _chat(client, "a").status_code == 200
    assert _chat(client, "a").status_code == 429
    assert _chat(client, "b").status_code == 200


def test_stream_endpoint_shares_chat_limit(client, settings, monkeypatch, fake_llm):
    monkeypatch.setattr(settings, "rate_limit_chat_per_minute", 1)
    assert _chat(client).status_code == 200
    assert _chat(client, stream=True).status_code == 429


def test_daily_limit(client, settings, monkeypatch, fake_llm):
    monkeypatch.setattr(settings, "rate_limit_chat_per_day", 2)
    codes = [_chat(client).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert "daily" in _chat(client).json()["detail"].lower()


def test_rate_limited_request_does_not_call_llm(client, settings, monkeypatch, fake_llm):
    monkeypatch.setattr(settings, "rate_limit_chat_per_minute", 1)
    _chat(client)
    _chat(client)
    assert len(fake_llm.calls) == 1


def test_public_endpoint_limited_per_ip(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_public_per_minute", 3)
    codes = [client.post("/api/contest/lookup", json={"input": "nonsense"}).status_code
             for _ in range(4)]
    assert codes == [400, 400, 400, 429]


def test_disabled(client, settings, monkeypatch, fake_llm):
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    monkeypatch.setattr(settings, "rate_limit_chat_per_minute", 1)
    assert [_chat(client).status_code for _ in range(3)] == [200, 200, 200]
