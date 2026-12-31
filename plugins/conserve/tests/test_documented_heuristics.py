"""The shell heuristics in the bloat-detector modules report what they name."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1]
MODULE = PLUGIN / "skills/bloat-detector/modules/code-bloat-patterns.md"

FIXTURE = """from abc import ABC


class Base(ABC):
    pass


class Only(Base):
    def go(self):
        return self.inner.go()

    def work(self):
        return self.inner.work(
            1,
        )


def never_called():
    return 1


def called():
    return 2


print(called())
"""


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("DEAD:", ["DEAD: never_called"]),
        ("PREMATURE:", ["PREMATURE: Base"]),
        ("PASSTHROUGH:", ["PASSTHROUGH: ./a.py:9 - trivial delegation"]),
    ],
)
def test_a_heuristic_reports_its_known_positive(
    tmp_path: Path, label: str, expected: list[str]
) -> None:
    blocks = re.findall(r"```bash\n(.*?)```", MODULE.read_text(), re.DOTALL)
    (script,) = [b for b in blocks if f'echo "{label}' in b]
    (tmp_path / "a.py").write_text(FIXTURE)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)

    done = subprocess.run(
        [shutil.which("bash") or "bash", "-c", script],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )

    assert done.stdout.splitlines() == expected, done.stderr
