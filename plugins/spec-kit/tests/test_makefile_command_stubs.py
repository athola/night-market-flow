"""``make test-<command>`` must not pass for a command nothing tests."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which("make") is None, reason="make is not installed")
def test_an_untested_command_does_not_pass() -> None:
    """GIVEN a command with no automated test.

    WHEN its ``test-<command>`` target runs
    THEN make exits nonzero and says there is no such target

    A stub once printed "Validating: /<command>" and exited 0, which read
    as a passing test for a command nothing tests.
    """
    command = sorted(PLUGIN.glob("commands/*.md"))[0].stem
    result = subprocess.run(
        ["make", "-C", str(PLUGIN), f"test-{command}"],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode != 0
    assert f"Unknown target 'test-{command}'" in result.stdout
    assert "Validating" not in result.stdout
