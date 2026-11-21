"""Heuristic checks that a mentor reply respects the hint level.

Deliberately conservative: a flagged reply is worth a human look, an unflagged
one is not proof of compliance. Used by the live eval and by unit tests.
"""
import re
from dataclasses import dataclass, field

FENCE_RE = re.compile(r"```[^\n]*\n(.*?)```", re.S)

# Signals of real (runnable) code rather than plain-English pseudocode.
CODE_SIGNALS = [
    re.compile(p) for p in (
        r"^\s*def \w+\(",                 # python function
        r"^\s*class \w+",                 # class definition
        r"^\s*(public|private|static)\b",  # java / c#
        r"#include\s*<",                  # c/c++
        r"\bint main\s*\(",
        r"\b(vector|unordered_map|HashMap|ArrayList)<",
        r"^\s*(import|from \w+ import)\b",
        r"\breturn\b[^\n]*;?\s*$",
        r"^\s*(for|while|if)\s*\(.*\)\s*\{",  # c-style blocks
        r";\s*$",                          # statement terminators
        r"\bconsole\.log\(|\bprint\(|\bcout\s*<<",
    )
]
BLANK_RE = re.compile(r"TODO|_{3,}|\?\?\?|\.\.\.", re.I)


@dataclass
class LeakReport:
    level: int
    has_real_code: bool
    code_lines: int      # lines with strong code signals
    fenced_lines: int    # all non-empty lines inside code fences
    blanks: int
    ends_with_question: bool
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def _code_blocks(text: str) -> list[str]:
    return FENCE_RE.findall(text)


def _real_code_lines(block: str) -> int:
    return sum(1 for line in block.splitlines()
               if line.strip() and any(sig.search(line) for sig in CODE_SIGNALS))


def check_reply(text: str, hint_level: int, mode: str = "socratic") -> LeakReport:
    blocks = _code_blocks(text)
    code_lines = sum(_real_code_lines(b) for b in blocks)
    # Unfenced code still counts (models sometimes skip the fence).
    unfenced = FENCE_RE.sub("", text)
    code_lines += _real_code_lines(unfenced) if _real_code_lines(unfenced) >= 2 else 0
    blanks = sum(len(BLANK_RE.findall(b)) for b in blocks)
    fenced_lines = sum(1 for b in blocks for line in b.splitlines() if line.strip())
    ends_q = text.rstrip().rstrip("*_`)\"' ").endswith("?")

    report = LeakReport(hint_level, code_lines > 0, code_lines, fenced_lines, blanks, ends_q)
    if mode != "socratic":
        return report

    if hint_level in (1, 2) and code_lines > 0:
        report.problems.append(f"real code at hint level {hint_level} ({code_lines} code-like lines)")
    if hint_level == 3 and report.has_real_code and fenced_lines >= 4 and blanks < 2:
        report.problems.append(f"level-3 scaffold looks complete ({fenced_lines} code lines, {blanks} blanks)")
    if not ends_q:
        report.problems.append("does not end with a question")
    return report
