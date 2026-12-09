"""Contest context reaches the mentor: daily, biweekly, restored sessions, and
hints start over when the focused problem changes. (Found by browser E2E.)"""
import pytest

import main
from tests.conftest import bearer

WEEKLY = {
    "platform": "LeetCode", "contest": "Weekly Contest 435", "contest_id": 435,
    "problems": [
        {"number": "1", "title": "Alpha", "tags": [], "url": "u1", "content": "Alpha statement"},
        {"number": "2", "title": "Beta", "tags": [], "url": "u2", "content": "Beta statement"},
    ],
}
DAILY = {
    "date": "2026-11-21", "platform": "LeetCode", "contest": "Daily Challenge",
    "problem": {"number": 1, "title": "Daily Thing", "slug": "daily-thing", "tags": ["Tree"], "url": "u"},
}


@pytest.fixture
def contests(monkeypatch):
    fetched = []

    async def fake_lc(number, contest_type="weekly"):
        fetched.append((number, contest_type))
        return dict(WEEKLY, contest=f"{contest_type.title()} Contest {number}")

    async def fake_daily():
        return DAILY

    async def fake_detail(client, slug):
        return {"content": "<p>Daily statement</p>", "exampleTestcases": "[1,2]"}

    import contest
    monkeypatch.setattr(main, "fetch_leetcode_contest", fake_lc)
    monkeypatch.setattr(main, "fetch_daily_question", fake_daily)
    monkeypatch.setattr(contest, "_fetch_question_detail", fake_detail)
    return fetched


def _chat(client, msg, **kw):
    r = client.post("/api/chat", json={"session_id": kw.pop("session", "c"), "message": msg, **kw},
                    headers=bearer())
    assert r.status_code == 200, r.text
    return r.json()


def test_daily_problem_reaches_the_mentor(client, fake_llm, contests):
    """Regression: contest_input 'daily' was unparseable, so the mentor had no idea
    which problem 'Start with mentor' meant."""
    _chat(client, "where do I start?", contest_input="daily", problem_number="1")
    kw = fake_llm.calls[-1]
    assert "Daily Thing" in kw["contest_context"] and "Daily statement" in kw["contest_context"]
    assert kw["focused_problem"] == "Q1: Daily Thing"


def test_lookup_accepts_daily(client, fake_llm, contests):
    """Regression: 'Start with mentor' leaves 'daily' in the contest box, and
    searching it returned 'Could not parse contest'."""
    r = client.post("/api/contest/lookup", json={"input": "daily"})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["contest"] == "Daily Challenge"
    assert [p["title"] for p in data["problems"]] == ["Daily Thing"]


def test_biweekly_is_not_fetched_as_weekly(client, fake_llm, contests):
    r = client.post("/api/contest/lookup", json={"input": "LC biweekly 150"})
    assert r.status_code == 200
    assert contests == [(150, "biweekly")]


def test_restored_session_refocuses_stored_contest(client, fake_llm, contests):
    """After restoring, the input box holds the contest *title* (not parseable);
    the stored contest must still be used and re-focused."""
    _chat(client, "q1 attempt", contest_input="LC 435", problem_number="1")
    _chat(client, "now q2", contest_input="Weekly Contest 435", problem_number="2")
    kw = fake_llm.calls[-1]
    assert kw["focused_problem"] == "Q2: Beta"
    assert "Beta statement" in kw["contest_context"]


def test_session_remembers_focused_problem(client, fake_llm, contests):
    _chat(client, "hi", contest_input="LC 435", problem_number="2")
    data = client.get("/api/session/c", headers=bearer()).json()
    assert data["focused_problem"] == "2"


def test_changing_problem_restarts_hints(client, fake_llm, contests):
    _chat(client, "tried", contest_input="LC 435", problem_number="1")
    assert client.post("/api/session/c/hint-level", json={}, headers=bearer()).json() == {"hint_level": 2}
    _chat(client, "same problem", contest_input="LC 435", problem_number="1")
    assert fake_llm.calls[-1]["hint_level"] == 2
    _chat(client, "other problem", contest_input="LC 435", problem_number="2")
    assert fake_llm.calls[-1]["hint_level"] == 1


def test_changing_contest_restarts_hints(client, fake_llm, contests):
    _chat(client, "tried", contest_input="LC 435", problem_number="1")
    client.post("/api/session/c/hint-level", json={}, headers=bearer())
    _chat(client, "new contest, same number", contest_input="LC 436", problem_number="1")
    assert fake_llm.calls[-1]["hint_level"] == 1
