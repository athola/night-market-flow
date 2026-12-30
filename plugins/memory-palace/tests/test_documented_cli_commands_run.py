"""Documented CLI commands start, and a search says where things are.

``memory_palace_cli.py`` imports the ``memory_palace`` package and its
dependencies, so ``python scripts/memory_palace_cli.py`` stops at the
first import anywhere but an activated environment. On 2026-12-28 the
knowledge-navigator agent ran that command as told, could not search, and
answered ``found: false`` for concepts the palaces held.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from memory_palace.palace_manager import MemoryPalaceManager

ROOT = Path(__file__).parents[1]
CLI = "scripts/memory_palace_cli.py"
SCRIPT = re.compile(r"scripts/\w+\.py")
RUNNER = 'uv run --no-project --with-editable "${CLAUDE_PLUGIN_ROOT}" python'
DOCS = sorted(
    p
    for folder in ("agents", "commands", "skills")
    for p in (ROOT / folder).rglob("*.md")
)


def _invocations(text: str) -> list[str]:
    """Code-block lines that run a plugin script, with continuations joined."""
    blocks = re.findall(r"^ *```[^\n]*\n(.*?)^ *```", text, re.S | re.M)
    joined = "\n".join(blocks).replace("\\\n", " ")
    return [
        re.sub(r"\s+", " ", line).strip()
        for line in joined.splitlines()
        if SCRIPT.search(line) and not line.strip().startswith("#")
    ]


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: str(p.relative_to(ROOT)))
def test_every_documented_invocation_uses_the_plugin_environment(doc: Path) -> None:
    for line in _invocations(doc.read_text(encoding="utf-8")):
        assert line.startswith(RUNNER), line


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: str(p.relative_to(ROOT)))
def test_every_documented_script_exists(doc: Path) -> None:
    named = {n for x in _invocations(doc.read_text("utf-8")) for n in SCRIPT.findall(x)}
    assert [name for name in sorted(named) if not (ROOT / name).exists()] == []


def test_the_documented_commands_are_actually_found() -> None:
    found = sum(len(_invocations(d.read_text(encoding="utf-8"))) for d in DOCS)
    assert found >= 10


@pytest.fixture
def palaces(tmp_path: Path) -> Path:
    manager = MemoryPalaceManager(None, str(tmp_path / "palaces"))
    palace = manager.create_palace("Security Keep", "engineering")
    palace["associations"] = {
        "oauth-rotation": {"label": "Refresh tokens", "location": "auth-vault"},
        "unplaced": {"label": "Session cookies"},
    }
    manager.save_palace(palace)
    manager.update_master_index()
    return tmp_path / "palaces"


def _search(palaces: Path, *args: str) -> str:
    done = subprocess.run(
        [sys.executable, str(ROOT / CLI), "search", *args],
        cwd=palaces.parent,
        env={**os.environ, "PALACES_DIR": str(palaces)},
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def test_search_prints_label_and_location(palaces: Path) -> None:
    out = _search(palaces, "refresh tokens")
    assert "Palace: Security Keep" in out
    assert "oauth-rotation: Refresh tokens (location: auth-vault)" in out


def test_search_says_when_a_concept_has_no_location(palaces: Path) -> None:
    assert "unplaced: Session cookies (location: not set)" in _search(
        palaces, "cookies"
    )


@pytest.mark.parametrize("kind", ["semantic", "fuzzy"])
def test_a_concept_is_found_by_its_own_name(palaces: Path, kind: str) -> None:
    assert "auth-vault" in _search(palaces, "oauth-rotation", "--type", kind)
