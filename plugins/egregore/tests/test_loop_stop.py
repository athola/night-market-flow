"""What stops the loop stops it for every hook and for the watchdog.

Each test drives the shipped entry points as processes, with a stub
``claude`` as the only agent on PATH.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parent.parent

pytestmark = pytest.mark.skipif(shutil.which("jq") is None, reason="needs jq")


class Project:
    """A scratch project with a manifest and a stub agent."""

    def __init__(self, root: Path) -> None:
        """Lay out the stub agent and the environment that finds it."""
        self.root = root
        stubs = root / "bin"
        stubs.mkdir()
        claude = stubs / "claude"
        claude.write_text("#!/bin/sh\nexit 0\n")
        claude.chmod(0o755)
        jq = Path(str(shutil.which("jq"))).parent
        path = f"{stubs}:{jq}:/usr/bin:/bin"
        self.env = {"HOME": str(root), "PATH": path}
        self.manifest = root / ".egregore" / "manifest.json"

    def _run(self, *argv: str, stdin: str = "") -> str:
        done = subprocess.run(
            argv,
            cwd=self.root,
            env=self.env,
            input=stdin,
            capture_output=True,
            text=True,
            check=True,
        )
        return done.stdout.strip()

    def cli(self, *args: str) -> object:
        script = str(PLUGIN / "scripts" / "manifest.py")
        return json.loads(self._run(sys.executable, script, *args))

    def hook(self, name: str, **payload: str) -> dict:
        script = str(PLUGIN / "hooks" / f"{name}.py")
        out = self._run(sys.executable, script, stdin=json.dumps(payload))
        return json.loads(out) if out else {}

    def watchdog_relaunches(self) -> bool:
        egregore = self.manifest.parent
        for leftover in ("watchdog.log", "pid", "relaunch-state"):
            (egregore / leftover).unlink(missing_ok=True)
        self._run("bash", str(PLUGIN / "scripts" / "watchdog.sh"))
        log = egregore / "watchdog.log"
        return log.exists() and "Relaunching" in log.read_text()

    def is_driven(self) -> bool:
        """Report the answer, after checking that every reader gives it."""
        answers = {
            "stop": self.hook("stop_hook").get("decision") == "block",
            "session_start": bool(self.hook("session_start_hook")),
            "prompt": bool(self.hook("user_prompt_hook", prompt="hello")),
            "watchdog": self.watchdog_relaunches(),
        }
        assert len(set(answers.values())) == 1, answers
        return answers["stop"]

    def age(self, hours: int) -> None:
        data = json.loads(self.manifest.read_text())
        started = datetime.now(timezone.utc) - timedelta(hours=hours)
        data["started_at"] = started.isoformat()
        self.manifest.write_text(json.dumps(data))


@pytest.fixture
def project(tmp_path: Path) -> Project:
    return Project(tmp_path)


def test_dismiss_stops_the_loop(project: Project) -> None:
    project.cli("init", "--prompt", "one", "--prompt", "two")
    assert project.is_driven()

    # The harness runs this hook on the dismiss prompt, before the command.
    assert project.hook("user_prompt_hook", prompt="/egregore:dismiss") == {}
    project.cli("dismiss")

    assert not project.is_driven()
    assert project.cli("next") is None
    assert not (project.manifest.parent / "pid").exists()


def test_dismiss_survives_a_new_work_item(project: Project) -> None:
    project.cli("init", "--prompt", "one")
    project.cli("dismiss")
    project.cli("add", "--source", "prompt", "--ref", "found by a scan")

    assert not project.is_driven()


def test_resume_starts_a_dismissed_loop_again(project: Project) -> None:
    project.cli("init", "--prompt", "one")
    project.cli("dismiss")

    project.cli("resume")

    assert project.is_driven()
    assert project.cli("next")["status"] == "active"


def test_a_bounded_run_stops_when_its_window_expires(project: Project) -> None:
    project.cli("init", "--bounded", "--window", "2h", "--prompt", "one")
    project.age(hours=1)
    assert project.is_driven()

    project.age(hours=3)

    assert not project.is_driven()
    assert project.cli("next") is None
    project.cli("resume")
    assert project.is_driven()


def test_an_indefinite_run_has_no_window(project: Project) -> None:
    project.cli("init", "--window", "2h", "--prompt", "one")
    project.age(hours=300)

    assert project.is_driven()


def test_a_window_that_cannot_be_read_is_refused(project: Project) -> None:
    with pytest.raises(subprocess.CalledProcessError) as refused:
        project.cli("init", "--bounded", "--window", "soon", "--prompt", "one")

    assert "window" in refused.value.stderr


def test_a_bounded_run_can_be_resumed_without_a_limit(project: Project) -> None:
    project.cli("init", "--bounded", "--window", "2h", "--prompt", "one")

    project.cli("resume", "--indefinite")
    project.age(hours=300)

    assert project.is_driven()


def test_an_indefinite_run_can_be_resumed_with_a_limit(project: Project) -> None:
    project.cli("init", "--prompt", "one")

    project.cli("resume", "--bounded", "--window", "2h")
    project.age(hours=3)

    assert not project.is_driven()
