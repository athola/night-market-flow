"""The python-linter agent's before and after examples show a real change."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

AGENT = Path(__file__).resolve().parents[1] / "agents" / "python-linter.md"
PAIR = re.compile(
    r"^### (?P<rule>[A-Z]+\d+):.*?"
    r"\*\*Wrong:\*\*\n```python\n(?P<wrong>.*?)```.*?"
    r"\*\*Correct:\*\*\n```python\n(?P<correct>.*?)```",
    re.MULTILINE | re.DOTALL,
)
PAIRS = {m["rule"]: m for m in PAIR.finditer(AGENT.read_text(encoding="utf-8"))}
MAX_LINE = 88


@pytest.mark.unit
def test_every_lint_rule_has_an_example_pair() -> None:
    assert {"D205", "E501", "PLR2004", "PLC0415", "PLR0915"} <= set(PAIRS)


@pytest.mark.unit
@pytest.mark.parametrize("rule", sorted(PAIRS))
def test_correct_example_differs_from_the_wrong_one(rule: str) -> None:
    assert PAIRS[rule]["wrong"] != PAIRS[rule]["correct"]


@pytest.mark.unit
def test_line_length_example_breaks_the_rule_and_then_meets_it() -> None:
    pair = PAIRS["E501"]
    assert max(map(len, pair["wrong"].splitlines())) > MAX_LINE
    assert max(map(len, pair["correct"].splitlines())) <= MAX_LINE
