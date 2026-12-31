"""Every improve-skills option an issue tells people to run is documented."""

from __future__ import annotations

import re
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]


def test_options_named_in_promoted_issues_exist_in_the_command() -> None:
    script = (PLUGIN / "scripts/auto_promote_learnings.py").read_text()
    command = (PLUGIN / "commands/improve-skills.md").read_text()
    usage = command.split("## Usage", 1)[1].split("\n## ", 1)[0]

    named = re.findall(r"/abstract:improve-skills (--[a-z-]+)", script)
    assert named
    assert [flag for flag in named if flag not in usage] == []


def test_from_issues_reads_the_label_the_script_sets() -> None:
    script = (PLUGIN / "scripts/auto_promote_learnings.py").read_text()
    command = (PLUGIN / "commands/improve-skills.md").read_text()
    (label,) = re.findall(r'"--label",\s*"([^"]+)"', script)
    assert f'--label "{label}"' in command
