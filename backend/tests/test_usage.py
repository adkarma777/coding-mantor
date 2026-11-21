"""Usage/cost rows are written for chat replies and background summaries."""
import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tests.conftest import _DB_URL, bearer


def _rows(sql):
    async def run():
        eng = create_async_engine(_DB_URL, poolclass=NullPool)
        async with eng.connect() as c:
            out = (await c.execute(text(sql))).mappings().all()
        await eng.dispose()
        return out
    return asyncio.run(run())


def test_usage_recorded_for_both_endpoints(client, fake_llm):
    for ep in ("/api/chat", "/api/chat/stream"):
        r = client.post(ep, json={"session_id": "u1", "message": "hi"}, headers=bearer())
        assert r.status_code == 200
    rows = _rows("SELECT kind, provider, model, input_tokens, output_tokens, success, "
                 "user_id IS NOT NULL AS has_user, session_id IS NOT NULL AS has_session "
                 "FROM llm_usage ORDER BY id")
    assert len(rows) == 2
    for row in rows:
        assert row["kind"] == "chat" and row["model"] == "fake-model"
        assert (row["input_tokens"], row["output_tokens"]) == (100, 20)
        assert row["success"] and row["has_user"] and row["has_session"]


def test_usage_survives_session_delete(client, fake_llm):
    client.post("/api/chat", json={"session_id": "keep", "message": "hi"}, headers=bearer())
    client.delete("/api/session/keep", headers=bearer())
    rows = _rows("SELECT session_id FROM llm_usage")
    assert len(rows) == 1 and rows[0]["session_id"] is None


def test_summary_runs_in_background_only_for_long_history(client, fake_llm, monkeypatch):
    import main
    # 10 messages (5 turns) triggers should_summarize; short history must NOT summarize.
    for i in range(5):
        client.post("/api/chat", json={"session_id": "s", "message": f"m{i}"}, headers=bearer())
    assert fake_llm.summaries == []

    # Long history: make the threshold tiny so the 10th message triggers a summary.
    monkeypatch.setattr(main, "SUMMARY_TOKEN_THRESHOLD", 1)
    for i in range(5):
        client.post("/api/chat/stream", json={"session_id": "s2", "message": f"m{i}"}, headers=bearer())
    assert fake_llm.summaries == [10]
    rows = _rows("SELECT summary FROM sessions WHERE session_key = 's2'")
    assert rows[0]["summary"] == "SUMMARY"
    kinds = [r["kind"] for r in _rows("SELECT kind FROM llm_usage ORDER BY id")]
    assert kinds.count("summary") == 1
