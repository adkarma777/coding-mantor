"""Health/readiness probes, CORS policy, observability setup."""
from types import SimpleNamespace


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_ready_reports_db_and_redis(client):
    r = client.get("/ready")
    assert r.status_code == 200
    body = r.json()
    assert body["database"] == "ok"
    assert body["redis"].startswith("unavailable")     # tests run without Redis


def test_ready_503_when_db_down(client, monkeypatch):
    import main

    class Broken:
        def connect(self):
            raise ConnectionError("db down")

    monkeypatch.setattr(main, "engine", Broken())
    r = client.get("/ready")
    assert r.status_code == 503 and r.json()["database"] == "error"


def _preflight(client, origin):
    return client.options("/api/chat", headers={
        "Origin": origin,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type",
    })


def test_cors_allows_configured_origin(client):
    r = _preflight(client, "http://localhost:5173")
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_cors_rejects_unknown_origin(client):
    r = _preflight(client, "https://evil.example")
    assert "access-control-allow-origin" not in r.headers


def test_cors_exposes_rate_limit_headers(client):
    r = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert "Retry-After" in r.headers["access-control-expose-headers"]


def test_sentry_disabled_without_dsn():
    from observability import setup_sentry
    assert setup_sentry(SimpleNamespace(sentry_dsn="")) is False


def test_sentry_never_sends_bodies_or_pii(monkeypatch):
    import sentry_sdk
    from observability import setup_sentry
    captured = {}
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: captured.update(kw))
    ok = setup_sentry(SimpleNamespace(sentry_dsn="https://k@o0.ingest.sentry.io/1",
                                      sentry_environment="test", sentry_traces_sample_rate=0.1))
    assert ok
    assert captured["send_default_pii"] is False
    assert captured["max_request_body_size"] == "never"
