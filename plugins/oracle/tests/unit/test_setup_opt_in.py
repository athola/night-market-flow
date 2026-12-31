"""Running setup is the opt-in that lets the daemon start."""

from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import daemon_lifecycle
import pytest

from oracle.provision import provision_venv

PLUGIN = Path(__file__).parents[2]


def _uv(returncode: int):
    def run(argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(argv, returncode, "", "boom")

    return run


@pytest.mark.parametrize("returncode, opted_in", [(0, True), (1, False)])
def test_only_a_successful_setup_writes_the_sentinel(
    tmp_path: Path, returncode: int, opted_in: bool
) -> None:
    """A failed setup leaves the daemon off."""
    with patch("oracle.provision.subprocess.run", _uv(returncode)):
        provision_venv(tmp_path / "venv")

    assert (tmp_path / ".oracle-enabled").exists() is opted_in


def test_session_start_reaches_the_daemon_after_setup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The hook finds the sentinel where setup wrote it."""
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    with patch("oracle.provision.subprocess.run", _uv(0)):
        provision_venv(tmp_path / "venv")
    payload = json.dumps({"hook_event_name": "SessionStart", "session_id": "s"})
    monkeypatch.setattr(sys, "stdin", io.StringIO(payload))

    with (
        patch("daemon_lifecycle.is_provisioned", return_value=True),
        patch("daemon_lifecycle._register_session"),
        patch("daemon_lifecycle._start_daemon") as start,
    ):
        daemon_lifecycle.main()

    start.assert_called_once_with()


def test_setup_skill_provisions_the_directory_the_hook_reads() -> None:
    """Skill commands do not inherit the variable, so it is passed by name."""
    skill = (PLUGIN / "skills" / "setup" / "SKILL.md").read_text()

    assert 'CLAUDE_PLUGIN_DATA="${CLAUDE_PLUGIN_DATA}"' in skill


def test_daemon_from_another_version_is_recognized(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An upgrade must not leave the old daemon behind and start a second."""
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    old = tmp_path / "oracle" / "0.9" / "src" / "oracle" / "daemon.py"
    old.parent.mkdir(parents=True)
    old.write_text("import time; time.sleep(30)\n")
    ours = str(tmp_path / "daemon.port")
    theirs = str(tmp_path / "elsewhere" / "daemon.port")

    for port_file, expected in ((ours, True), (theirs, False)):
        proc = subprocess.Popen([sys.executable, str(old), "--port-file", port_file])
        try:
            assert daemon_lifecycle._pid_is_daemon(proc.pid) is expected
        finally:
            proc.kill()
            proc.wait()
