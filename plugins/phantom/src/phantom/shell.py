"""The shell behind the model's ``bash`` tool.

Each command runs in a new ``bash`` that starts in the directory and with
the environment the previous one ended with. Shell variables that are not
exported, functions and aliases do not carry over.

Output goes to files, so a command that leaves a program running in the
background returns as soon as the shell itself is done. A command still
running at the time limit gets SIGINT, which a background job of a
non-interactive shell ignores: the foreground stops and programs started
with ``&`` keep running. A foreground that ignores SIGINT is killed with
its whole process group, background jobs included.
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import tempfile
from pathlib import Path
from typing import IO

__all__ = ["ShellSession"]

# The EXIT trap records where the command left the shell, whether it ends
# normally, by ``exit`` or by an interrupt.
_WRAPPER = r"""
__phantom_state=$1
__phantom_command=$2
set --
trap '__phantom_status=$?
{ printf "%s\0" "$PWD"; env -0; } > "$__phantom_state"
exit $__phantom_status' EXIT
eval "$__phantom_command"
"""


class ShellSession:
    """Working directory and environment carried from one command to the next.

    Args:
        timeout: Seconds a command may hold the shell.
        grace: Seconds between the interrupt and the kill.
    """

    def __init__(self, timeout: float = 30.0, grace: float = 2.0) -> None:
        self.timeout = timeout
        self.grace = grace
        self._cwd: str | None = None
        self._env: dict[str, str] | None = None

    def restart(self) -> None:
        """Go back to the directory and environment of this process."""
        self._cwd = None
        self._env = None

    def run(self, command: str) -> tuple[str, bool]:
        """Run ``command``; return its output and whether it failed."""
        if self._cwd is not None and not os.path.isdir(self._cwd):
            gone = self._cwd
            self.restart()
            return f"{gone} no longer exists. The shell was restarted.", True
        with (
            tempfile.TemporaryDirectory() as scratch,
            tempfile.TemporaryFile() as out,
            tempfile.TemporaryFile() as err,
        ):
            state = Path(scratch) / "state"
            try:
                proc = subprocess.Popen(
                    ["bash", "-c", _WRAPPER, "bash", str(state), command],
                    stdin=subprocess.DEVNULL,
                    stdout=out,
                    stderr=err,
                    cwd=self._cwd,
                    env=self._env,
                    # A group of its own, so a signal reaches the command
                    # and everything it started, and nothing of ours.
                    start_new_session=True,
                )
            except (OSError, ValueError) as e:
                # ValueError: the command holds a NUL or a lone surrogate.
                return f"Could not run the command: {e}", True
            timed_out = False
            try:
                proc.wait(self.timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                self._stop(proc)
            except BaseException:
                self._stop(proc)
                raise
            self._keep(state)
            output = _read(out)
            errors = _read(err)

        if errors:
            output += f"\nSTDERR:\n{errors}"
        if timed_out:
            note = f"Command timed out after {self.timeout:g}s"
            return (f"{output}\n{note}" if output else note), True
        failed = proc.returncode != 0
        if failed and not output.strip():
            output = f"Command exited {proc.returncode} with no output"
        return output or "(no output)", failed

    def _stop(self, proc: subprocess.Popen) -> None:
        """End the foreground command of ``proc``."""
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGINT)
        try:
            proc.wait(self.grace)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()

    def _keep(self, state: Path) -> None:
        """Adopt the directory and environment the shell reported.

        A shell that was killed, replaced by ``exec``, or given an EXIT trap
        of the command's own reports nothing, and the session stays as it was.
        """
        try:
            report = state.read_bytes()
        except FileNotFoundError:
            return
        if not report.endswith(b"\0"):
            return
        cwd, *entries = os.fsdecode(report[:-1]).split("\0")
        self._cwd = cwd
        self._env = dict(entry.split("=", 1) for entry in entries if "=" in entry)


def _read(stream: IO[bytes]) -> str:
    stream.seek(0)
    return stream.read().decode("utf-8", errors="replace")
