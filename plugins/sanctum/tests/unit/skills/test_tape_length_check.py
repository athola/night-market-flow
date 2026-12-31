"""The tape length check in the tape-validation module runs as written."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

MODULE = (
    Path(__file__).resolve().parents[3]
    / "skills/tutorial-updates/modules/tape-validation.md"
)


def _check(tape: Path, *limit: str) -> str:
    """Run the documented shell function on a tape and return what it prints."""
    blocks = re.findall(r"```bash\n(.*?)```", MODULE.read_text(), re.DOTALL)
    (function,) = [b for b in blocks if b.startswith("check_tape_length()")]
    script = f'{function}\ncheck_tape_length "$@"'
    return subprocess.run(
        ["bash", "-euc", script, "bash", str(tape), *limit],
        capture_output=True,
        text=True,
        check=True,
    ).stdout


@pytest.mark.parametrize(
    ("sleeps", "warns"),
    [
        ("Sleep 2s\nSleep 500ms\n", False),
        ("Sleep 60s\n", False),
        ("Sleep 59.8s\nSleep 300ms\n", True),
        ("Sleep 61\n", True),
        ("Sleep .5\n", False),
        ('Type "Sleep 90s"\n', False),
        ("", False),
    ],
)
def test_warns_only_above_sixty_seconds_of_sleep(
    tmp_path: Path, sleeps: str, warns: bool
) -> None:
    tape = tmp_path / "demo.tape"
    tape.write_text(f"Output demo.gif\n{sleeps}")
    assert ("WARNING" in _check(tape)) is warns


def test_limit_can_be_changed(tmp_path: Path) -> None:
    tape = tmp_path / "demo.tape"
    tape.write_text("Sleep 20s\n")
    assert "20.0s of Sleep, above 10s" in _check(tape, "10")
