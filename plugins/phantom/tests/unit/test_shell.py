"""Tests for phantom.shell: the bash tool's session.

Feature: One shell session per agent run
    As the model driving the computer-use loop
    I want my directory and exports to persist and background programs to
    run on their own, so that a command behaves as it does in a terminal
"""

from __future__ import annotations

import os
import signal
import time
from pathlib import Path

import pytest

from phantom.shell import ShellSession


def _alive(pid: int) -> bool:
    """Whether ``pid`` is running; a zombie awaiting its parent is not."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except FileNotFoundError:
        return False
    return stat.rsplit(")", 1)[1].split()[0] != "Z"


def _gone(pid: int) -> bool:
    """Whether ``pid`` dies within a moment of the signal that hit it."""
    deadline = time.monotonic() + 2
    while _alive(pid):
        if time.monotonic() > deadline:
            return False
        time.sleep(0.02)
    return True


@pytest.fixture
def started():
    """Pids the test started in the background, killed afterwards."""
    pids: list[int] = []
    yield pids
    for pid in pids:
        if _alive(pid):
            os.kill(pid, signal.SIGKILL)


def test_a_background_program_does_not_hold_the_call(started):
    shell = ShellSession(timeout=5)
    begin = time.monotonic()
    output, failed = shell.run("sleep 30 & echo $!")
    started.append(int(output.strip()))

    assert not failed
    assert time.monotonic() - begin < 4
    assert _alive(started[0])


def test_directory_and_exports_persist_between_calls(tmp_path):
    shell = ShellSession()
    shell.run(f"cd {tmp_path} && export PHANTOM_T=kept")

    assert shell.run("pwd; echo $PHANTOM_T") == (f"{tmp_path}\nkept\n", False)


def test_an_unset_variable_stays_unset(monkeypatch):
    monkeypatch.setenv("PHANTOM_T", "inherited")
    shell = ShellSession()
    shell.run("unset PHANTOM_T")

    assert shell.run('echo "[${PHANTOM_T-gone}]"')[0] == "[gone]\n"


def test_state_survives_a_command_that_exits_non_zero(tmp_path):
    shell = ShellSession()
    output, failed = shell.run(f"cd {tmp_path}; exit 3")

    assert failed
    assert output == "Command exited 3 with no output"
    assert shell.run("pwd")[0] == f"{tmp_path}\n"


def test_restart_forgets_the_session(tmp_path):
    shell = ShellSession()
    shell.run(f"cd {tmp_path}")
    shell.restart()

    assert shell.run("pwd")[0].strip() == os.getcwd()


def test_a_slow_foreground_command_is_stopped(started):
    shell = ShellSession(timeout=1, grace=1)
    output, failed = shell.run("echo before; sh -c 'echo $$; exec sleep 30'")
    pid = int(output.split()[1])
    started.append(pid)

    assert failed
    assert output.startswith("before\n")
    assert "timed out after 1s" in output
    assert _gone(pid)


def test_a_foreground_command_ignoring_the_interrupt_is_still_stopped(started):
    shell = ShellSession(timeout=1, grace=1)
    output, failed = shell.run("trap '' INT; sh -c 'echo $$; exec sleep 30'")
    pid = int(output.split()[0])
    started.append(pid)

    assert failed
    assert _gone(pid)


def test_background_programs_survive_a_timeout(started):
    shell = ShellSession(timeout=1, grace=1)
    earlier = int(shell.run("sleep 30 & echo $!")[0])
    output, failed = shell.run("sleep 30 & echo $!; sleep 30")
    same_call = int(output.split()[0])
    started.extend([earlier, same_call])

    assert failed
    assert _alive(earlier)
    assert _alive(same_call)


def test_a_command_that_cannot_be_passed_to_bash_is_reported():
    output, failed = ShellSession().run("echo \0")

    assert failed
    assert output.startswith("Could not run the command")
