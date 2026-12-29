"""The context-optimizer agent counts with commands and repeats nothing."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

AGENT = Path(__file__).resolve().parents[1] / "agents" / "context-optimizer.md"


def _section(name: str) -> str:
    text = AGENT.read_text(encoding="utf-8")
    return text.split(f"## {name}\n", 1)[1].split("\n## ", 1)[0]


@pytest.mark.unit
def test_exclusions_are_listed_once() -> None:
    items = re.findall(r"^- .+$", _section("When NOT To Use"), re.MULTILINE)
    assert items
    assert len(items) == len(set(items))


@pytest.mark.unit
def test_totals_come_from_a_command() -> None:
    """A small model counted 23 files where there were 22."""
    workflow = _section("Agent Workflow")
    assert "-name SKILL.md | wc -l" in workflow
    assert "-print0 | xargs -0 wc -w" in workflow
