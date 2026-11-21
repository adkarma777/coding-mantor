from tests.conftest import bearer


def _turn(client, i, session="order", sub="user_1", stream=False):
    ep = "/api/chat/stream" if stream else "/api/chat"
    r = client.post(ep, json={"session_id": session, "message": f"U{i}"}, headers=bearer(sub))
    assert r.status_code == 200, r.text
    return r


def test_message_order_across_both_endpoints(client, fake_llm):
    for i in range(1, 9):
        _turn(client, i, stream=(i % 2 == 0))
    expected = [x for i in range(1, 9) for x in (f"U{i}", f"A{i}")]

    conv = client.get("/api/session/order", headers=bearer()).json()["conversation"]
    assert [m["content"] for m in conv] == expected
    assert [m["role"] for m in conv] == ["user", "assistant"] * 8

    listed = client.get("/api/sessions", headers=bearer()).json()["sessions"]
    assert listed[0]["session_key"] == "order" and listed[0]["message_count"] == 16


def test_llm_receives_full_history_in_order(client, fake_llm):
    for i in range(1, 4):
        _turn(client, i)
    history = [m["content"] for m in fake_llm.calls[-1]["conversation"]]
    assert history == ["U1", "A1", "U2", "A2", "U3"]


def test_stream_persists_assistant_reply(client, fake_llm):
    r = _turn(client, 1, stream=True)
    assert '"done": true' in r.text
    conv = client.get("/api/session/order", headers=bearer()).json()["conversation"]
    assert [m["role"] for m in conv] == ["user", "assistant"]


def test_cannot_read_or_write_another_users_session(client, fake_llm):
    _turn(client, 1, session="private", sub="alice")
    # read
    r = client.get("/api/session/private", headers=bearer("mallory"))
    assert r.json()["conversation"] == []
    # write
    r = client.post("/api/chat", json={"session_id": "private", "message": "x"},
                    headers=bearer("mallory"))
    assert r.status_code == 403
    # delete is a no-op for non-owner
    client.delete("/api/session/private", headers=bearer("mallory"))
    conv = client.get("/api/session/private", headers=bearer("alice")).json()["conversation"]
    assert len(conv) == 2


def test_delete_session(client, fake_llm):
    _turn(client, 1, session="gone")
    client.delete("/api/session/gone", headers=bearer())
    assert client.get("/api/session/gone", headers=bearer()).json()["conversation"] == []


# ── session list: summaries + keyset pagination ──────────────────────────────

def test_list_is_lightweight_and_titled_by_first_user_message(client, fake_llm):
    client.post("/api/chat", json={"session_id": "titled", "message": "How do I avoid TLE on Q3? " * 5},
                headers=bearer())
    item = client.get("/api/sessions", headers=bearer()).json()["sessions"][0]
    assert set(item) == {"session_key", "title", "message_count", "contest", "hint_level",
                         "created_at", "updated_at"}
    assert item["title"].startswith("How do I avoid TLE on Q3?") and item["title"].endswith("…")
    assert len(item["title"]) <= 61 and item["message_count"] == 2


def test_list_orders_by_last_activity(client, fake_llm):
    for key in ("old", "new"):
        client.post("/api/chat", json={"session_id": key, "message": "hi"}, headers=bearer())
    client.post("/api/chat", json={"session_id": "old", "message": "again"}, headers=bearer())
    keys = [s["session_key"] for s in client.get("/api/sessions", headers=bearer()).json()["sessions"]]
    assert keys == ["old", "new"]


def test_pagination_walks_all_sessions_once(client, fake_llm):
    created = [f"page{i:02d}" for i in range(7)]
    for key in created:
        client.post("/api/chat", json={"session_id": key, "message": "hi"}, headers=bearer())
    seen, cursor, pages = [], None, 0
    while True:
        params = {"limit": 3, **({"cursor": cursor} if cursor else {})}
        page = client.get("/api/sessions", params=params, headers=bearer()).json()
        seen += [s["session_key"] for s in page["sessions"]]
        pages += 1
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert pages == 3
    assert seen == list(reversed(created))


def test_list_only_shows_own_sessions(client, fake_llm):
    client.post("/api/chat", json={"session_id": "alice1", "message": "hi"}, headers=bearer("alice"))
    assert client.get("/api/sessions", headers=bearer("bob")).json()["sessions"] == []


def test_bad_cursor_and_limits(client):
    assert client.get("/api/sessions", params={"cursor": "garbage!!"}, headers=bearer()).status_code == 400
    assert client.get("/api/sessions", params={"limit": 0}, headers=bearer()).status_code == 422
    assert client.get("/api/sessions", params={"limit": 101}, headers=bearer()).status_code == 422


# ── input validation ─────────────────────────────────────────────────────────

def test_chat_input_validation(client, fake_llm):
    ok = {"session_id": "valid_key-1", "message": "hi"}
    assert client.post("/api/chat", json=ok, headers=bearer()).status_code == 200
    bad = [
        {**ok, "session_id": "a b"},               # bad chars
        {**ok, "session_id": "x" * 65},            # too long
        {**ok, "message": ""},                     # empty
        {**ok, "message": "x" * 8001},             # too long (token abuse)
        {**ok, "mode": "jailbreak"},               # unknown mode
    ]
    for body in bad:
        assert client.post("/api/chat", json=body, headers=bearer()).status_code == 422, body
    assert fake_llm.calls.__len__() == 1


def test_uuid_session_keys_accepted(client, fake_llm):
    key = "3f2b8c9e-1d4a-4c6b-9e7f-0a1b2c3d4e5f"
    assert client.post("/api/chat", json={"session_id": key, "message": "hi"}, headers=bearer()).status_code == 200
    assert client.get(f"/api/session/{key}", headers=bearer()).json()["conversation"][0]["content"] == "hi"
    assert client.get("/api/session/bad%20key", headers=bearer()).status_code == 422
