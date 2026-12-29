"""The skill-improver report names what it did not do, and why."""

from __future__ import annotations

from pathlib import Path

import pytest

AGENT = Path(__file__).resolve().parents[1] / "agents" / "skill-improver.md"


def _output() -> str:
    return AGENT.read_text(encoding="utf-8").split("## Output", 1)[1]


@pytest.mark.parametrize(
    "rule",
    [
        "Name every opportunity you did not act on",
        "Noticed on the way",
        "Worth discussing (2.0 to 5.0)",
    ],
)
def test_report_states_the_rule(rule: str) -> None:
    assert rule in " ".join(_output().split())


def test_no_opportunity_is_reported_only_as_a_count() -> None:
    assert "Deferred: 7 (priority <5.0)" not in _output()


def test_the_report_points_only_to_records_that_exist() -> None:
    # LEARNINGS.md is regenerated from the logs and never held deferrals.
    assert "deferred improvements in LEARNINGS.md" not in _output()
