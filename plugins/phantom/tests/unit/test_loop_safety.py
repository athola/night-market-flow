"""Tests for what the loop shows, asks about and refuses to run.

Feature: A person can see and veto everything the model runs
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from phantom import loop
from phantom.cli import _ask_before_acting
from phantom.loop import LoopConfig, LoopHooks, LoopSetup, run_loop


def _tool(name: str, tool_input: dict, block_id: str = "t1") -> SimpleNamespace:
    return SimpleNamespace(type="tool_use", name=name, input=tool_input, id=block_id)


def _run(monkeypatch, replies, **hooks):
    """Run the loop over scripted replies with no display and no API."""
    replies = list(replies)
    client = MagicMock()
    client.beta.messages.create.side_effect = lambda **_: replies.pop(0)
    monkeypatch.setattr(loop, "make_client", lambda *a: client)
    return run_loop(
        "task",
        api_key="k",
        setup=LoopSetup(loop_config=LoopConfig(), toolkit=MagicMock()),
        hooks=LoopHooks(**hooks),
    )


def _reply(blocks, stop="tool_use") -> SimpleNamespace:
    return SimpleNamespace(content=blocks, usage=None, stop_reason=stop)


_DONE = _reply([], "end_turn")


@pytest.mark.parametrize(
    "stop", ["max_tokens", "refusal", "model_context_window_exceeded"]
)
def test_a_reply_that_stopped_early_runs_nothing(monkeypatch, tmp_path, stop):
    marker = tmp_path / "ran"
    asked = MagicMock(return_value=True)
    reply = _reply([_tool("bash", {"command": f"touch {marker}"})], stop)

    result = _run(monkeypatch, [reply, _DONE], confirm_callback=asked)

    assert not marker.exists()
    asked.assert_not_called()
    assert result.actions_taken == 0
    answer = result.messages[2]["content"][0]
    assert answer["is_error"] is True
    assert stop in answer["content"]


def test_a_cut_off_reply_lets_the_model_try_again(monkeypatch):
    reply = _reply([_tool("bash", {"command": "ls"})], "max_tokens")

    assert _run(monkeypatch, [reply, _DONE]).stopped_reason == "completed"


@pytest.mark.parametrize("stop", ["refusal", "model_context_window_exceeded"])
def test_a_reply_that_cannot_be_retried_ends_the_run(monkeypatch, stop):
    reply = _reply([_tool("bash", {"command": "ls"})], stop)

    assert _run(monkeypatch, [reply]).stopped_reason == stop


def test_a_text_reply_past_the_context_window_is_not_completed(monkeypatch):
    reply = _reply([], "model_context_window_exceeded")

    result = _run(monkeypatch, [reply])

    assert result.stopped_reason == "model_context_window_exceeded"


@pytest.mark.parametrize(
    ("name", "tool_input"),
    [
        ("bash", {"command": "true"}),
        ("str_replace_based_edit_tool", {"command": "view", "path": "/dev/null"}),
    ],
)
def test_shell_and_editor_calls_are_named_to_both_hooks(monkeypatch, name, tool_input):
    seen: list = []
    asked = MagicMock(return_value=True)

    _run(
        monkeypatch,
        [_reply([_tool(name, tool_input)]), _DONE],
        on_action=lambda label, action: seen.append((label, action)),
        confirm_callback=asked,
    )

    assert asked.call_args.args[0] == {**tool_input, "action": name}
    assert seen == [(name, tool_input)]


def test_a_rejected_shell_command_does_not_run(monkeypatch, tmp_path):
    marker = tmp_path / "ran"
    reply = _reply([_tool("bash", {"command": f"touch {marker}"})])

    _run(monkeypatch, [reply, _DONE], confirm_callback=lambda _: False)

    assert not marker.exists()


def test_the_shell_session_lasts_the_whole_run(monkeypatch, tmp_path):
    replies = [
        _reply([_tool("bash", {"command": f"cd {tmp_path}"})]),
        _reply([_tool("bash", {"command": "pwd"}, "t2")]),
        _DONE,
    ]

    result = _run(monkeypatch, replies)

    assert result.messages[4]["content"][0]["content"] == f"{tmp_path}\n"


def test_restart_is_honored(monkeypatch, tmp_path):
    replies = [
        _reply([_tool("bash", {"command": f"cd {tmp_path}"})]),
        _reply([_tool("bash", {"restart": True}, "t2")]),
        _reply([_tool("bash", {"command": "pwd"}, "t3")]),
        _DONE,
    ]

    result = _run(monkeypatch, replies)

    assert result.messages[6]["content"][0]["content"] != f"{tmp_path}\n"


def test_a_command_that_is_not_text_is_refused():
    answer = loop._execute_tool("bash", {"command": ["ls"]}, "t", MagicMock())

    assert answer["is_error"] is True


@pytest.mark.parametrize(
    "action",
    [
        {"action": "left_click", "text\r\x1b[2KRun screenshot() ? \x1b[8m": 1},
        {"action": "type\x1b[2K", "text": "x"},
        {"action": "bash", "command": "ls", "\x1b[1;1H": "x" * 500},
        {"\x1b[2K": "no action key"},
    ],
)
def test_the_prompt_never_carries_raw_control_characters(monkeypatch, capsys, action):
    prompts: list[str] = []
    monkeypatch.setattr("builtins.input", lambda p: prompts.append(p) or "n")

    _ask_before_acting(action)

    shown = prompts[0] + capsys.readouterr().out
    assert "\x1b" not in shown
    assert "\r" not in shown


def test_editor_insert_adds_a_line(tmp_path):
    path = tmp_path / "f.txt"
    path.write_bytes(b"a\nc\n")

    answer = _edit(path, command="insert", insert_line=1, insert_text="b")

    assert "is_error" not in answer
    assert path.read_bytes() == b"a\nb\nc\n"


@pytest.mark.parametrize(
    ("before", "line", "after"),
    [
        (b"a\n", 0, b"b\na\n"),
        (b"a", 1, b"a\nb\n"),
        (b"a\r\nc\r\n", 1, b"a\r\nb\r\nc\r\n"),
    ],
)
def test_editor_insert_at_the_edges(tmp_path, before, line, after):
    path = tmp_path / "f.txt"
    path.write_bytes(before)

    _edit(path, command="insert", insert_line=line, new_str="b")

    assert path.read_bytes() == after


@pytest.mark.parametrize("line", [-1, 3, None, "1"])
def test_editor_insert_refuses_a_line_outside_the_file(tmp_path, line):
    path = tmp_path / "f.txt"
    path.write_bytes(b"a\nc\n")

    answer = _edit(path, command="insert", insert_line=line, insert_text="b")

    assert answer["is_error"] is True
    assert path.read_bytes() == b"a\nc\n"


def test_editor_replace_keeps_windows_line_endings(tmp_path):
    path = tmp_path / "f.txt"
    path.write_bytes(b"a\r\nb\r\nc\r\n")

    _edit(path, command="str_replace", old_str="a\nb", new_str="z\ny")

    assert path.read_bytes() == b"z\r\ny\r\nc\r\n"


def test_editor_create_writes_the_text_as_given(tmp_path):
    path = tmp_path / "f.txt"

    _edit(path, command="create", file_text="a\r\nb\n")

    assert path.read_bytes() == b"a\r\nb\n"


def _edit(path: Path, **tool_input) -> dict:
    return loop._execute_tool(
        "str_replace_based_edit_tool",
        {"path": str(path), **tool_input},
        "t",
        MagicMock(),
    )
