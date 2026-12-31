"""Calls and paths the command files tell the model to use."""

from __future__ import annotations

import re
from pathlib import Path

COMMANDS = Path(__file__).resolve().parents[1] / "commands"


def test_the_tasks_manager_snippet_passes_a_config() -> None:
    """``config`` has no default, so the snippet must pass it."""
    text = (COMMANDS / "speckit-implement.md").read_text()
    call = re.search(r"TasksManager\((.*?)^\s*\)", text, re.S | re.M).group(1)

    assert "config=SPECKIT_CONFIG" in call


def test_template_paths_and_script_calls_are_well_formed() -> None:
    """A doubled folder name and a doubled --json both shipped once."""
    for path in COMMANDS.glob("*.md"):
        text = path.read_text()
        assert ".specify.specify" not in text, path.name
        for line in text.splitlines():
            assert line.count("--json") + line.count(" -Json") <= 1 or (
                "create-new-feature" not in line
            ), f"{path.name}: {line}"
