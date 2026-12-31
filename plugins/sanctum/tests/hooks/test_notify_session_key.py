"""Both notification hooks must name one state file for one Claude session.

Claude Code starts each hook under its own shell. Outside tmux and zellij the
state was named after that shell's process id, so the prompt hook and the Stop
hook never read the same file: every reply notified, and every prompt left a
blank file in the temp directory.
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hooks"))

import session_complete_notify as notify  # noqa: E402 - hooks dir joins sys.path above

_TERMINAL_VARIABLES = (
    "ZELLIJ_SESSION_NAME",
    "TMUX",
    "SSH_TTY",
    "TTY",
    "GPG_TTY",
    "TERM_PROGRAM",
    "CLAUDE_NO_NOTIFICATIONS",
)


@pytest.fixture(autouse=True)
def _plain_terminal(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in _TERMINAL_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))


def _payload(monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO(text))


def _stop_hook_key(monkeypatch: pytest.MonkeyPatch, payload: str, ppid: str) -> str:
    """Run the Stop hook and return the state key it hands to the background."""
    launched: list[list[str]] = []
    monkeypatch.setenv("PPID", ppid)
    monkeypatch.setattr(
        notify.subprocess, "Popen", lambda argv, **_: launched.append(argv)
    )
    _payload(monkeypatch, payload)
    with pytest.raises(SystemExit):
        notify.main()
    return launched[0][3]


def test_a_prompt_clears_the_flag_the_stop_hook_set(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    payload = json.dumps({"session_id": "abc-123"})
    key = _stop_hook_key(monkeypatch, payload, ppid="100")
    state = notify.NotificationState.load(key)
    state.record_notification("h")
    assert notify.NotificationState.load(key).notified_since_input is True

    monkeypatch.setenv("PPID", "200")
    _payload(monkeypatch, payload)
    notify.clear_notification_state()

    assert notify.NotificationState.load(key).notified_since_input is False
    assert len(list(tmp_path.glob(".claude-notify-*"))) == 1


def test_two_sessions_in_one_project_keep_separate_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = _stop_hook_key(monkeypatch, '{"session_id": "one"}', ppid="100")
    second = _stop_hook_key(monkeypatch, '{"session_id": "two"}', ppid="100")
    assert first != second


@pytest.mark.parametrize("payload", ["", "not json", "[]", '{"session_id": 7}'])
def test_without_a_session_id_the_terminal_names_the_state(
    monkeypatch: pytest.MonkeyPatch, payload: str
) -> None:
    assert _stop_hook_key(monkeypatch, payload, ppid="4242").startswith("term_4242_")


def test_a_prompt_before_any_notification_leaves_no_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """There is no flag to clear, so a blank file says nothing."""
    _payload(monkeypatch, '{"session_id": "abc"}')
    notify.clear_notification_state()
    assert list(tmp_path.glob(".claude-notify-*")) == []


def test_a_clock_set_back_does_not_repeat_a_notification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The stored time was then ahead of now, and load dropped it."""
    clock = {"wall": 1_000_000.0, "monotonic": 500.0}
    monkeypatch.setattr(
        notify,
        "time",
        SimpleNamespace(
            time=lambda: clock["wall"], monotonic=lambda: clock["monotonic"]
        ),
    )
    state = notify.NotificationState.load("s")
    state.record_notification("h")
    state.clear_input_flag()

    clock["wall"] -= 60
    clock["monotonic"] += 1

    assert notify.NotificationState.load("s").should_notify("h")[0] is False


def test_a_first_notification_just_after_boot_is_sent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The monotonic clock starts near zero, close to the "never" default."""
    monkeypatch.setattr(
        notify, "time", SimpleNamespace(time=time.time, monotonic=lambda: 1.0)
    )
    assert notify.NotificationState.load("s").should_notify("h") == (True, "ok")
