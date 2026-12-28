"""The skill-improver keeps the comparison rules that ADR-0042 measured."""

from __future__ import annotations

from pathlib import Path

import pytest

AGENT = Path(__file__).resolve().parents[1] / "agents" / "skill-improver.md"


@pytest.mark.parametrize(
    "rule",
    [
        "Settle the number of unseen tasks before running them",
        "Run both versions on those again before treating one as damage",
        "Find out what loads the skill before judging it",
        "name each task by its full commit hash",
        "keep the failures that repeat",
        "When the halves disagree or tie, adopt none",
        "Keep that same starting version each time",
        "count fixed and broken for each kind too",
    ],
)
def test_comparison_step_states_the_rule(rule: str) -> None:
    text = AGENT.read_text(encoding="utf-8")
    step = text.split("#### C. ", 1)[1].split("#### D. ", 1)[0]
    assert rule in " ".join(step.split())
