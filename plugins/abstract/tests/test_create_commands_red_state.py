"""A missing file is not a failing test of what the file would do.

The create commands accepted ``FileNotFoundError`` as RED. Any file at that
path turns it green, whatever it says, so the check proved nothing about the
skill, the hook or the command.
"""

from __future__ import annotations

from pathlib import Path

import pytest

COMMANDS = Path(__file__).resolve().parents[1] / "commands"
CREATE = ["create-skill.md", "create-hook.md", "create-command.md"]


def _text(name: str) -> str:
    return " ".join((COMMANDS / name).read_text(encoding="utf-8").split())


@pytest.mark.parametrize("name", CREATE)
def test_a_missing_file_does_not_count_as_red(name: str) -> None:
    text = _text(name)
    assert "FAILED - FileNotFoundError" not in text
    assert "A missing file is not RED" in text


@pytest.mark.parametrize("name", CREATE)
def test_the_author_looks_for_one_that_exists_first(name: str) -> None:
    """Every description costs words in the listing each session reads."""
    text = _text(name)
    assert "Extend it instead" in text
    assert text.index("Extend it instead") < text.index("A missing file is not RED")


def test_a_skill_the_baseline_does_not_need_is_not_written() -> None:
    assert "stop: the skill has nothing to add" in _text("create-skill.md")
