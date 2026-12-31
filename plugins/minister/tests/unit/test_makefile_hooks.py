"""``make install-hooks`` installs the repository's pre-commit config."""

from __future__ import annotations

import subprocess
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]


def test_install_hooks_targets_the_config_at_the_repository_root() -> None:
    """The plugin directory holds no config of its own."""
    done = subprocess.run(
        ["make", "-n", "install-hooks"],
        cwd=PLUGIN,
        capture_output=True,
        text=True,
        check=True,
    )

    assert "git rev-parse --show-toplevel" in done.stdout
