"""The shell parser is checked against bash, which is the definition.

Random commands are run by a real bash whose only programs are stubs, one
of them a ``git`` that records a commit. Every commit bash ran must be one
the parser reports. The reverse is not checked: ``false && git commit``
runs nothing, and a guard is right to look at it.

The vocabulary leaves out what the parser does not follow: a command in a
default value (``${X:-git commit}``), a script file (``bash run.sh``),
and an array literal broken by a heredoc.
"""

from __future__ import annotations

import importlib.util
import random
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

_SOURCE = (
    Path(__file__).resolve().parents[1] / "plugins/leyline/src/leyline/shell_command.py"
)
_SPEC = importlib.util.spec_from_file_location("shell_command_under_test", _SOURCE)
assert _SPEC is not None
assert _SPEC.loader is not None
shell_command = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(shell_command)

BASH = shutil.which("bash")
COMMANDS = 1500
PIECES = [
    *["git commit -m x"] * 4,
    *["git commit -nm 'a b'", "git push", "echo hi", "true", "false", "cat "],
    *["'", '"', "$(", "`", ")", "(", "{ ", "}", "\\", "it's", "$((1+2))"],
    *["; ", "; ", "&&", "||", "|", " | sh", "\n", "&", " ", " ", " # c"],
    *["<<EOF\n", "\nEOF\n", "<<'E'\n", "\nE\n", " >f ", " 2>&1 ", "<("],
    *["bash -c '", 'bash -c "', "eval ", "sudo ", "env A=1 ", "X=1 ", "X=$("],
    *["f() {", "; }; f", "if true; ", "then ", "; fi", "! "],
    *["case x in x) ", ";; esac", "for i in 1; do ", "; done"],
]
STUBS = {
    "git": '[ "$1" = commit ] && echo ran >> "$LOG"\nexit 0',
    "sudo": 'exec "$@"',
    "env": 'exec /usr/bin/env "$@"',
    "cat": 'exec /bin/cat "$@"',
}


def _ran_a_commit(command: str, box: Path, log: Path) -> bool:
    try:
        subprocess.run(
            [str(BASH), "-c", command],
            cwd=box / "work",
            env={"PATH": str(box / "bin"), "LOG": str(log)},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False
    return log.exists()


@pytest.mark.skipif(BASH is None, reason="needs bash")
def test_every_commit_bash_runs_is_reported(tmp_path: Path) -> None:
    (tmp_path / "work").mkdir()
    (tmp_path / "bin").mkdir()
    for name, body in STUBS.items():
        stub = tmp_path / "bin" / name
        stub.write_text(f"#!{BASH}\n{body}\n")
        stub.chmod(0o755)
    for name in ("bash", "sh"):
        (tmp_path / "bin" / name).symlink_to(str(BASH))
    pick = random.Random(20250205)
    commands = [
        "".join(pick.choice(PIECES) for _ in range(pick.randint(1, 8)))
        for _ in range(COMMANDS)
    ]
    with ThreadPoolExecutor(4) as pool:
        ran = pool.map(
            lambda item: _ran_a_commit(item[1], tmp_path, tmp_path / f"log{item[0]}"),
            enumerate(commands),
        )
        committed = [command for command, did in zip(commands, ran) if did]
    # Fewer means the stubs broke, and an empty list would pass below.
    assert len(committed) > COMMANDS / 50
    missed = [c for c in committed if not shell_command.is_git_commit(c)]
    assert missed == []
