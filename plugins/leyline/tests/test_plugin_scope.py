"""An installation is updated and reinstalled at the scope it was made at.

``claude plugin`` finds a project or local installation only from inside
that project, and uninstall and install act on user scope unless told
otherwise.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


@pytest.fixture
def home(tmp_path: Path) -> Path:
    """Return a home with one installation per scope and a recording claude."""
    project = tmp_path / "my project"
    project.mkdir()
    plugins = tmp_path / ".claude" / "plugins"
    plugins.mkdir(parents=True)
    installed = {
        "u@m": [{"scope": "user"}],
        "p@m": [{"scope": "project", "projectPath": str(project)}],
        "l@m": [{"scope": "local", "projectPath": str(project)}],
        "gone@m": [{"scope": "project", "projectPath": str(tmp_path / "gone")}],
        "org@m": [{"scope": "managed"}],
    }
    (plugins / "installed_plugins.json").write_text(
        json.dumps({"version": 2, "plugins": installed})
    )
    claude = tmp_path / "claude"
    claude.write_text('#!/bin/sh\necho "$PWD|$*" >> "$HOME/log"\n')
    claude.chmod(0o755)
    return tmp_path


def _run(home: Path, *command: str) -> subprocess.CompletedProcess[str]:
    env = {
        "HOME": str(home),
        "PATH": f"{home}{os.pathsep}/usr/bin{os.pathsep}/bin",
        "TMPDIR": str(home),
    }
    return subprocess.run(
        command, env=env, cwd=home, capture_output=True, text=True, check=False
    )


def _calls(home: Path) -> set[tuple[str, ...]]:
    log = home / "log"
    lines = log.read_text().splitlines() if log.exists() else []
    return {tuple(line.split("|", 1)) for line in lines}


def _expected(home: Path, verb: str) -> set[tuple[str, ...]]:
    project = str(home / "my project")
    return {
        (str(home), f"plugin {verb} u@m"),
        (project, f"plugin {verb} --scope project p@m"),
        (project, f"plugin {verb} --scope local l@m"),
    }


def test_update_names_the_scope_and_runs_in_the_project(home: Path) -> None:
    """A removed project is reported, and nothing is run for it."""
    result = _run(home, sys.executable, str(SCRIPTS / "update_all_plugins.py"))

    managed = (str(home), "plugin update --scope managed org@m")
    assert _calls(home) == _expected(home, "update") | {managed}
    assert "gone" in result.stdout
    assert result.returncode == 1


def test_reinstall_keeps_each_scope(home: Path) -> None:
    """What cannot be installed again is not uninstalled."""
    result = _run(home, sys.executable, str(SCRIPTS / "reinstall_all_plugins.py"))

    assert result.returncode == 0, result.stdout
    assert _calls(home) == _expected(home, "uninstall --keep-data") | _expected(
        home, "install"
    )
    assert "gone@m" in result.stdout
    assert "org@m" in result.stdout


def test_the_generated_script_keeps_each_scope(home: Path) -> None:
    """The script does what direct execution does."""
    script = str(SCRIPTS / "reinstall_all_plugins.py")
    generated = _run(home, sys.executable, script, "--generate-script")
    path = generated.stdout.split("Run with: bash ", 1)[1].strip()

    result = _run(home, "bash", path)

    assert result.returncode == 0, result.stderr
    assert _calls(home) == _expected(home, "uninstall --keep-data") | _expected(
        home, "install"
    )
