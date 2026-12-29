"""Agents fetch a named paper themselves and ask a person last (ADR-0043)."""

from __future__ import annotations

from pathlib import Path

import pytest

TOME = Path(__file__).resolve().parents[1]
FILES = [
    TOME / "agents" / "literature-reviewer.md",
    TOME / "skills" / "papers" / "SKILL.md",
]


@pytest.mark.parametrize("path", FILES, ids=["agent", "skill"])
def test_the_reader_is_the_way_to_read_a_paper(path: Path) -> None:
    text = " ".join(path.read_text(encoding="utf-8").split())

    assert "-m tome.channels.fetch paper" in text
    assert "`network`" in text
    assert "never a reason to ask" in text


def test_the_agent_no_longer_downloads_through_webfetch() -> None:
    text = FILES[0].read_text(encoding="utf-8")

    assert "Download PDF via WebFetch" not in text
