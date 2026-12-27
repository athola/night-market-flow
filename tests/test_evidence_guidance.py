"""Guidance about evidence keeps the clause that makes it work.

These hold the text in place. They do not show that following it helps.
"""

from __future__ import annotations

from pathlib import Path

import pytest

PLUGINS = Path(__file__).resolve().parents[1] / "plugins"


@pytest.mark.parametrize(
    ("module", "clause"),
    [
        (
            "abstract/skills/skills-eval-playbook/modules/pressure-testing.md",
            "with or without the skill, and the pass says nothing about the skill",
        ),
        (
            "abstract/skills/skills-eval-playbook/modules/pressure-testing.md",
            "Run each scenario twice: once with the skill loaded and once without it",
        ),
        (
            "minister/skills/release-health-gates/modules/quality-signals.md",
            "| Missing | No evidence was found | Blocked |",
        ),
        (
            "parseltongue/skills/python-performance/modules/benchmarking-tools.md",
            "A difference smaller than the spread is no result",
        ),
    ],
    ids=["hide-the-test", "run-a-control", "missing-blocks", "noise"],
)
def test_the_clause_is_still_there(module: str, clause: str) -> None:
    text = " ".join((PLUGINS / module).read_text(encoding="utf-8").split())
    assert clause in text
