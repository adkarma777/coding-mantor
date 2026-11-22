"""The 'Preferred language' setting only affects places where code is allowed."""
from llm_router import build_system_prompt
from tests.conftest import bearer


def test_language_only_where_code_is_allowed():
    for level in (1, 2):
        assert "C++" not in build_system_prompt(level, "socratic", "C++")
    assert "write it in C++" in build_system_prompt(3, "socratic", "C++")
    assert "write it in Java" in build_system_prompt(1, "explain", "Java")


def test_unknown_language_is_ignored():
    assert build_system_prompt(3, "socratic", "Brainfuck") == build_system_prompt(3, "socratic")


def test_language_reaches_the_llm(client, fake_llm):
    r = client.post("/api/chat", json={"session_id": "l", "message": "hi", "language": "Java"}, headers=bearer())
    assert r.status_code == 200
    assert fake_llm.calls[-1]["language"] == "Java"


def test_invalid_language_rejected(client, fake_llm):
    r = client.post("/api/chat", json={"session_id": "l", "message": "hi", "language": "COBOL"}, headers=bearer())
    assert r.status_code == 422
