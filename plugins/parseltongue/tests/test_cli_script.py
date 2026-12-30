"""The check-async command runs from any folder on a bare python3."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_documented_command_analyzes_a_folder(tmp_path: Path) -> None:
    text = (ROOT / "commands" / "check-async.md").read_text(encoding="utf-8")
    named = re.search(
        r'python3 "\$\{CLAUDE_PLUGIN_ROOT\}/(\S+)" analyze-async <PATH>', text
    )
    assert named is not None
    (tmp_path / "a.py").write_text("async def f():\n    pass\n", encoding="utf-8")

    # -I and -S leave out the environment that has the package installed.
    done = subprocess.run(
        [sys.executable, "-I", "-S", str(ROOT / named[1]), "analyze-async", "."],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )

    assert done.returncode == 0, done.stderr
    assert "a.py" in json.loads(done.stdout)["files"]
