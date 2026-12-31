"""Commands a skill tells the reader to run do what it says."""

from __future__ import annotations

import re
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

SKILLS = Path(__file__).resolve().parents[1] / "skills"


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_the_background_color_command_finishes(tmp_path: Path) -> None:
    """The documented composition terminates and lasts as long as its inputs."""
    text = (SKILLS / "media-composition" / "SKILL.md").read_text()
    section = text.split("### With Background Color", 1)[1]
    command = re.findall(r"```bash\n(.*?)```", section, re.S)[0]
    for name, seconds in (("top.gif", 1), ("bottom.gif", 2)):
        source = f"testsrc=duration={seconds}:size=100x50:rate=5"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", source, name],
            cwd=tmp_path,
            check=True,
            timeout=30,
        )

    subprocess.run(
        shlex.split(command.replace("\\\n", " ")),
        cwd=tmp_path,
        check=True,
        capture_output=True,
        timeout=20,
    )

    probe = subprocess.run(
        ["ffmpeg", "-i", "output.gif"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert "Duration: 00:00:02." in probe.stderr
    assert "800x600" in probe.stderr


def test_ttyd_is_not_installed_from_an_unrelated_project() -> None:
    """The Go path in this module once named a Bazel tool."""
    text = (SKILLS / "vhs-recording" / "modules" / "execution.md").read_text()

    assert "aspect-build" not in text
    assert "brew install ttyd" in text
