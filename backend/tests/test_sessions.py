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

    listed = next(s for s in client.get("/api/sessions", headers=bearer()).json()
                  if s["session_key"] == "order")
    assert [m["content"] for m in listed["messages"]] == expected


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
