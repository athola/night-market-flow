"""Every script command a conjure skill documents runs from any folder.

A skill is read in the user's project, where ``scripts/`` is the project's
own folder or absent. ``-S`` hides the venv's editable install, as a plain
``python3`` outside the venv would.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCS = sorted((ROOT / "skills").rglob("*.md"))
COMMAND = re.compile(r"\bpython3? +(?!-)(\S*scripts/\w+\.py\S*)")
PREFIX = '"${CLAUDE_PLUGIN_ROOT}/'
COMMANDS = [
    (doc.relative_to(ROOT).as_posix(), path)
    for doc in DOCS
    for path in COMMAND.findall(doc.read_text(encoding="utf-8"))
]


def test_the_skills_document_script_commands() -> None:
    """An empty match would pass the other tests without checking anything."""
    assert len({doc for doc, _ in COMMANDS}) > 8


def test_each_command_names_the_plugin_folder() -> None:
    """A bare ``scripts/`` path resolves in the user's project instead."""
    assert [c for c in COMMANDS if not c[1].startswith(PREFIX)] == []


@pytest.mark.parametrize(
    "script", sorted({re.sub(r".*(scripts/\w+\.py).*", r"\1", p) for _, p in COMMANDS})
)
def test_each_script_starts_from_an_unrelated_folder(
    script: str, tmp_path: Path
) -> None:
    """The script finds its own package without an install."""
    done = subprocess.run(  # nosec B603
        [sys.executable, "-S", str(ROOT / script), "--help"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert "usage:" in done.stdout
