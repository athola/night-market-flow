"""``delete`` backs ``/palace delete``."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).resolve().parents[2] / "scripts" / "memory_palace_cli.py"


def _run(tmp_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "HOME": str(tmp_path), "PALACES_DIR": str(tmp_path / "p")}
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


def test_delete_removes_one_palace_and_keeps_a_backup(tmp_path: Path) -> None:
    """Only the named palace goes."""
    _run(tmp_path, "create", "Keep", "a")
    _run(tmp_path, "create", "Drop", "b")
    palaces = {
        json.loads(p.read_text())["name"]: p
        for p in (tmp_path / "p").glob("*.json")
        if "name" in json.loads(p.read_text())
    }

    result = _run(tmp_path, "delete", palaces["Drop"].stem)

    assert result.returncode == 0, result.stdout + result.stderr
    assert not palaces["Drop"].exists()
    assert palaces["Keep"].exists()
    assert list(tmp_path.rglob(f"{palaces['Drop'].stem}_*.json"))


def test_delete_of_an_unknown_id_fails(tmp_path: Path) -> None:
    """A typo must not look like success."""
    result = _run(tmp_path, "delete", "nothing")

    assert result.returncode == 1
    assert "No palace" in result.stdout
