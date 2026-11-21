"""Hints are earned: one level at a time, with a user attempt at each level."""
from tests.conftest import bearer


def _say(client, msg="tried X", session="h"):
    r = client.post("/api/chat", json={"session_id": session, "message": msg}, headers=bearer())
    assert r.status_code == 200
    return r.json()


def _bump(client, body=None, session="h", sub="user_1"):
    return client.post(f"/api/session/{session}/hint-level", json=body or {}, headers=bearer(sub))


def test_cannot_escalate_before_trying(client, fake_llm):
    assert _bump(client).status_code == 404            # no session yet
    _say(client)
    assert _bump(client).json() == {"hint_level": 2}   # earned


def test_must_try_again_before_next_escalation(client, fake_llm):
    _say(client)
    assert _bump(client).status_code == 200
    r = _bump(client)
    assert r.status_code == 409
    assert "what you tried" in r.json()["detail"]
    _say(client, "tried Y")
    assert _bump(client).json() == {"hint_level": 3}


def test_cannot_jump_levels(client, fake_llm):
    """Regression: POST {"level": 3} used to skip straight to the code scaffold."""
    _say(client)
    r = _bump(client, {"level": 3})
    assert r.status_code == 409 and "one step" in r.json()["detail"]
    assert _bump(client, {"level": 2}).json() == {"hint_level": 2}


def test_max_level(client, fake_llm):
    for _ in range(2):
        _say(client)
        _bump(client)
    _say(client)
    r = _bump(client)
    assert r.status_code == 409 and "maximum" in r.json()["detail"]


def test_lowering_is_always_allowed(client, fake_llm):
    _say(client)
    _bump(client)
    assert _bump(client, {"level": 1}).json() == {"hint_level": 1}
    assert _bump(client, {"level": 0}).json() == {"hint_level": 1}   # clamped


def test_invalid_level(client, fake_llm):
    _say(client)
    assert _bump(client, {"level": "abc"}).status_code == 422


def test_other_user_cannot_change_level(client, fake_llm):
    _say(client)
    assert _bump(client, sub="mallory").status_code == 403


def test_escalate_flag_on_first_message_is_refused(client, fake_llm):
    """Escalation is applied before the new message is stored, so the very
    first message of a session cannot escalate (nothing tried yet)."""
    r = client.post("/api/chat", json={"session_id": "h", "message": "give hint", "escalate_hint": True},
                    headers=bearer())
    assert r.status_code == 200 and r.json()["hint_level"] == 1


def test_escalate_flag_in_chat_follows_same_rules(client, fake_llm):
    _say(client)                                   # attempt at level 1
    r = client.post("/api/chat", json={"session_id": "h", "message": "attempt at 2", "escalate_hint": True},
                    headers=bearer())
    assert r.json()["hint_level"] == 2
    # Bumping via the endpoint now is refused: no attempt since the last raise...
    _bump_after = client.post("/api/session/h/hint-level", json={}, headers=bearer())
    # ...except "attempt at 2" was stored AFTER the raise, so it counts.
    assert _bump_after.json() == {"hint_level": 3}
    assert client.get("/api/session/h", headers=bearer()).json()["hint_level"] == 3


def test_endpoint_bump_twice_without_message_is_refused(client, fake_llm):
    _say(client)
    assert _bump(client).status_code == 200
    assert _bump(client).status_code == 409
    assert client.get("/api/session/h", headers=bearer()).json()["hint_level"] == 2


def test_llm_sees_current_level(client, fake_llm):
    _say(client)
    _bump(client)
    _say(client)
    assert fake_llm.calls[-1]["hint_level"] == 2
