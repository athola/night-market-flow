"""Measure what changed in the working tree while a delegate ran.

A delegate's own list of changed files is a claim. This is the caller's
reading of the same fact, taken from git before and after the run.

It cannot see a path git ignores or one outside the repository, and it
cannot tell the delegate's edit from one somebody else made at the same
moment. Both limits are the caller's to know, so results are reported as
"changed while it ran".
"""

from __future__ import annotations

import os
import subprocess  # nosec B404
from pathlib import Path

#: Path to a signature of its state. ``HEAD`` is carried as an entry, so
#: work the delegate committed shows up over a clean tree.
Snapshot = dict[str, str]

_GIT_TIMEOUT_SECONDS = 30


def _git(cwd: Path, *args: str) -> str | None:
    """Return git's stdout, or None when it could not answer."""
    # A git hook exports GIT_DIR and GIT_INDEX_FILE, which would point
    # this at the hook's repository rather than at ``cwd``.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    try:
        done = subprocess.run(  # nosec B603 B607
            ["git", "--no-optional-locks", *args],
            cwd=cwd,
            env=env,
            check=False,
            capture_output=True,
            text=True,
            errors="surrogateescape",
            timeout=_GIT_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def snapshot(cwd: Path) -> Snapshot | None:
    """Record every path that differs from HEAD, or None outside a repository."""
    top = _git(cwd, "rev-parse", "--show-toplevel")
    if top is None:
        return None
    root = Path(top.rstrip("\n"))
    # --no-renames keeps one path per record, so the -z output splits cleanly.
    status = _git(
        root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames"
    )
    if status is None:
        return None
    state: Snapshot = {
        "HEAD": _git(root, "rev-parse", "--verify", "-q", "HEAD") or "none"
    }
    for record in filter(None, status.split("\0")):
        code, path = record[:2], record[3:]
        try:
            stat = (root / path).lstat()
            signature = f"{stat.st_mode} {stat.st_size} {stat.st_mtime_ns}"
        except OSError:
            signature = "absent"
        state[path] = f"{code} {signature}"
    return state


def changed_paths(
    before: Snapshot | None, after: Snapshot | None
) -> tuple[str, ...] | None:
    """Name each path whose state differs, or None when it was not measured."""
    if before is None or after is None:
        return None
    return tuple(
        sorted(
            path
            for path in before.keys() | after.keys()
            if before.get(path) != after.get(path)
        )
    )
