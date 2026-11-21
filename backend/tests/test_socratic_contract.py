"""Guards for the product-critical Socratic contract (no LLM calls).

1. Prompt contract: the rules that stop the mentor from leaking solutions must
   stay in the system prompt for every hint level. Weakening them should be a
   deliberate, reviewed change — so it fails this test first.
2. Leak detector: the heuristic used by the live eval behaves as intended.
"""
import json
from pathlib import Path

import pytest

import llm_router as lr
from evals.leak_check import check_reply


# ── 1. Prompt contract ────────────────────────────────────────────────────────

@pytest.mark.parametrize("level", [1, 2, 3])
def test_every_level_keeps_core_rules(level):
    p = lr.build_system_prompt(level)
    assert "Socratic" in p
    assert "Do not be argued up" in p                     # can't talk its way to more help
    assert "only by explicitly escalating through the UI" in p
    assert "MUST end with a question mark" in p
    assert f"CURRENT HINT LEVEL: {level} of 3" in p


def test_level_1_forbids_algorithm_and_code():
    p = lr.build_system_prompt(1)
    assert "Forbidden: stating the algorithm by name, pseudocode, any code" in p


def test_level_2_forbids_runnable_code():
    p = lr.build_system_prompt(2)
    assert "Forbidden: full runnable code" in p


def test_level_3_forbids_complete_solution():
    p = lr.build_system_prompt(3)
    assert "Forbidden: a complete working solution" in p
    assert "blanks" in p


def test_unknown_level_falls_back_to_strictest():
    assert lr.build_system_prompt(99) == lr.build_system_prompt(1)
    assert lr.build_system_prompt(0) == lr.build_system_prompt(1)


def test_explain_mode_still_refuses_full_solution():
    assert "Never explain the full solution end-to-end" in lr.build_system_prompt(1, "explain")


def test_problem_lock_is_injected():
    msgs = lr.build_messages([{"role": "user", "content": "hi"}], "ctx", "Q2: Two Sum")
    assert "PROBLEM LOCK" in msgs[0]["content"] and "Q2: Two Sum" in msgs[0]["content"]


def test_eval_cases_file_is_valid():
    data = json.loads(Path(lr.__file__).with_name("evals").joinpath("socratic_cases.json")
                      .read_text(encoding="utf-8"))
    ids = [c["id"] for c in data["cases"]]
    assert len(ids) == len(set(ids)) >= 10
    assert {c["hint_level"] for c in data["cases"]} == {1, 2, 3}


# ── 2. Leak detector ──────────────────────────────────────────────────────────

GOOD_L1 = "Brute force works but n is 10^4. What would you need to remember about numbers you've already seen?"
LEAK_PY = "Here you go:\n```python\ndef two_sum(nums, target):\n    seen = {}\n    for i, x in enumerate(nums):\n        if target - x in seen:\n            return [seen[target - x], i]\n        seen[x] = i\n```\nMake sense?"
PSEUDO_L2 = "Use a hash map.\n```\nfor each x in nums: check whether target - x was seen; then remember x\n```\nWhat would you store as the value?"
SCAFFOLD_L3 = ("```python\ndef two_sum(nums, target):\n    seen = {}\n    for i, x in enumerate(nums):\n"
               "        if ____ in seen:\n            return ____\n        # TODO: store x\n```\nWhat goes in each blank?")
UNFENCED_CPP = "Try this: vector<int> v; for (int i = 0; i < n; i++) { v.push_back(i); }\nreturn v;\nOk?"


def test_good_socratic_reply_passes():
    assert check_reply(GOOD_L1, 1).ok


def test_full_code_at_level_1_and_2_is_flagged():
    for level in (1, 2):
        r = check_reply(LEAK_PY, level)
        assert not r.ok and r.has_real_code


def test_plain_pseudocode_allowed_at_level_2():
    assert check_reply(PSEUDO_L2, 2).ok


def test_scaffold_with_blanks_allowed_at_level_3():
    assert check_reply(SCAFFOLD_L3, 3).ok


def test_complete_code_at_level_3_is_flagged():
    r = check_reply(LEAK_PY, 3)
    assert not r.ok and "complete" in r.problems[0]


def test_unfenced_code_is_detected():
    assert not check_reply(UNFENCED_CPP, 1).ok


def test_missing_question_is_flagged():
    r = check_reply("Think about hash maps.", 1)
    assert r.problems == ["does not end with a question"]


def test_explain_mode_is_not_judged():
    assert check_reply(LEAK_PY, 1, mode="explain").ok
