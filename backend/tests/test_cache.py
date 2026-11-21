"""Cache fallback is bounded and expiring; YouTube lookups are cached."""
import cache
from tests.conftest import bearer


def test_ttl_cache_is_bounded_lru():
    c = cache._TTLCache(max_entries=3)
    for k in "abcd":
        c.set(k, k, ttl=60)
    assert len(c) == 3 and c.get("a") is None          # oldest evicted
    c.get("b")                                          # touch b
    c.set("e", "e", ttl=60)
    assert c.get("b") == "b" and c.get("c") is None     # LRU, not FIFO


def test_ttl_cache_expires(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(cache.time, "monotonic", lambda: now[0])
    c = cache._TTLCache()
    c.set("k", "v", ttl=10)
    assert c.get("k") == "v"
    now[0] += 11
    assert c.get("k") is None and len(c) == 0


def test_video_key_normalizes_whitespace_and_case():
    assert cache.videos_cache_key("Two  Sum", "Weekly 1") == cache.videos_cache_key("two sum", "weekly 1")


def _count_searches(monkeypatch, result):
    import main
    calls = []

    async def fake_search(title, contest=""):
        calls.append((title, contest))
        return result
    monkeypatch.setattr(main, "search_for_problem", fake_search)
    return calls


def test_videos_endpoint_hits_youtube_once(client, monkeypatch):
    calls = _count_searches(monkeypatch, [{"title": "vid"}])
    for _ in range(3):
        r = client.get("/api/videos", params={"title": "Two Sum", "contest": "W1"}, headers=bearer())
        assert r.json() == {"videos": [{"title": "vid"}]}
    assert len(calls) == 1


def test_empty_video_results_cached_briefly(client, monkeypatch):
    calls = _count_searches(monkeypatch, [])
    client.get("/api/videos", params={"title": "Rare"}, headers=bearer())
    client.get("/api/videos", params={"title": "Rare"}, headers=bearer())
    assert len(calls) == 1
    expires_at, _ = cache._memory_cache._data[cache.videos_cache_key("Rare", "")]
    assert expires_at - cache.time.monotonic() <= cache.EMPTY_RESULT_TTL


def test_chat_reuses_cached_videos(client, fake_llm, monkeypatch):
    calls = _count_searches(monkeypatch, [{"title": "vid"}])
    contest = {"contest": "Weekly 1", "problems": [{"number": "2", "title": "Two Sum"}]}

    import main
    real_prepare = main._prepare_chat

    async def prepare_with_contest(req, db, user_id):
        user, session, conv, kw = await real_prepare(req, db, user_id)
        session.contest_data = contest
        return user, session, conv, kw
    monkeypatch.setattr(main, "_prepare_chat", prepare_with_contest)

    for i in range(3):
        r = client.post("/api/chat", json={"session_id": "v", "message": f"m{i}", "problem_number": "2"},
                        headers=bearer())
        assert r.json()["videos"] == [{"title": "vid"}]
    assert len(calls) == 1


def test_videos_query_validation(client):
    assert client.get("/api/videos", params={"title": ""}, headers=bearer()).status_code == 422
    assert client.get("/api/videos", params={"title": "x" * 201}, headers=bearer()).status_code == 422
