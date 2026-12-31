"""Secrets and injected records must not reach a session replay."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest

from scribe.redaction import redact
from scribe.session_parser import UserTurn, list_sessions, parse_session
from scribe.tape_generator import TapeConfig, generate_tape

# Synthetic: no real credential.
BODY = "Zq7Wm4Xk9Rt2" * 8
KEY = "sk-ant-api03-" + BODY
# A token whose pattern needs 20 characters, so a truncated one matches nothing.
TOKEN = "ghp_" + BODY


def _write(path: Path, records: list[dict[str, Any]]) -> Path:
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return path


def _user(content: Any, **extra: Any) -> dict[str, Any]:
    return {"type": "user", "message": {"content": content}, **extra}


def _assistant(*blocks: dict[str, Any]) -> dict[str, Any]:
    return {"type": "assistant", "message": {"content": list(blocks)}}


def _text(text: str) -> dict[str, Any]:
    return {"type": "text", "text": text}


def _tape(tmp_path: Path, records: list[dict[str, Any]]) -> str:
    path = _write(tmp_path / "s.jsonl", records)
    turns = parse_session(path, show="user,assistant,tools,thinking")
    return generate_tape(turns, TapeConfig())


def _leaks(tape: str) -> list[str]:
    """Every 8-character run of the key body that is still in the tape."""
    return [BODY[i : i + 8] for i in range(12) if BODY[i : i + 8] in tape]


@pytest.mark.parametrize(
    "records",
    [
        pytest.param([_user(f"here is my key {KEY}")], id="wrapped-user"),
        pytest.param([_assistant(_text(f"key: {KEY}"))], id="wrapped-assistant"),
        pytest.param(
            [_assistant({"type": "thinking", "thinking": f"use {KEY}"})],
            id="wrapped-thinking",
        ),
        pytest.param([_user(f"{KEY[:20]}\n{KEY[20:]}")], id="source-newline"),
        pytest.param([_user(f"{KEY[:6]}\n   {KEY[6:]}")], id="newline-short-head"),
        pytest.param(
            [_assistant(_text(KEY[:30]), _text(KEY[30:]))], id="adjacent-blocks"
        ),
        pytest.param(
            [_assistant(_text(KEY[:30])), _assistant(_text(KEY[30:]))],
            id="adjacent-records",
        ),
        pytest.param(
            [
                _assistant(
                    {
                        "type": "tool_use",
                        "name": "Bash",
                        "input": {"command": "echo " + "x" * 33 + " " + TOKEN},
                    }
                )
            ],
            id="truncated-command",
        ),
        pytest.param(
            [
                _user(
                    [
                        {
                            "type": "tool_result",
                            "tool_use_id": "t1",
                            "content": "y" * 100 + " " + TOKEN,
                        }
                    ]
                )
            ],
            id="truncated-result",
        ),
    ],
)
def test_no_part_of_a_key_reaches_the_tape(
    tmp_path: Path, records: list[dict[str, Any]]
) -> None:
    assert _leaks(_tape(tmp_path, records)) == []


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ('{"password": "hunter2secret"}', "hunter2secret"),
        ('{"api_key":"abcdef123456"}', "abcdef123456"),
        ('{\\"password\\": \\"correct horse\\"}', "horse"),
        ("export API_KEY='abc def'", "def"),
        ('password="correct horse battery"', "battery"),
        ('password="unterminated value here', "here"),
        ("Authorization: Basic dXNlcjpodW50ZXIyc2VjcmV0", "dXNlcjpodW50"),
        ("postgres://admin:hunter2secret@db.local/x", "hunter2secret"),
        ("redis://:hunter2secret@cache:6379", "hunter2secret"),
        (
            "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n-----END RSA PRIVATE KEY-----",
            "MIIEowIBAAKCAQEA",
        ),
    ],
)
def test_redact_hides_quoted_basic_url_and_pem_secrets(text: str, secret: str) -> None:
    assert secret not in redact(text)


@pytest.mark.parametrize(
    "text",
    [
        "Basic functionality works",
        "see https://example.com:8080/path for details",
        "risk-assessment of the\ntask-runner output",
        "value = load()\nreturn value",
    ],
)
def test_redact_leaves_ordinary_text_alone(text: str) -> None:
    assert redact(text) == text


def _mixed_records() -> list[dict[str, Any]]:
    return [
        _user("<system-reminder>injected</system-reminder>", isMeta=True),
        _user("This session is being continued", isCompactSummary=True),
        _user(
            "<task-notification>done</task-notification>",
            origin={"kind": "task-notification"},
        ),
        _user("peer message", origin={"kind": "peer"}),
        _user([_text("please fix"), _text("the bug")], origin={"kind": "human"}),
        _assistant(_text("on it")),
    ]


def test_only_the_human_message_becomes_a_user_turn(tmp_path: Path) -> None:
    turns = parse_session(_write(tmp_path / "s.jsonl", _mixed_records()))

    assert [t.text for t in turns if isinstance(t, UserTurn)] == ["please fix\nthe bug"]


def test_picker_previews_the_human_message(tmp_path: Path) -> None:
    _write(tmp_path / "s.jsonl", _mixed_records())

    info = list_sessions(base_dir=tmp_path)[0]

    assert (info.first_user_message, info.turn_count) == ("please fix\nthe bug", 1)


def test_picker_counts_turns_past_the_preview_window(tmp_path: Path) -> None:
    _write(tmp_path / "s.jsonl", [_user(f"turn {i}") for i in range(200)])

    assert list_sessions(base_dir=tmp_path)[0].turn_count == 200


def test_picker_preview_redacts_before_it_truncates(tmp_path: Path) -> None:
    _write(tmp_path / "s.jsonl", [_user("z" * 100 + " " + TOKEN)])

    assert _leaks(list_sessions(base_dir=tmp_path)[0].first_user_message) == []


@pytest.mark.parametrize("unit", ["sk-", "-sk-", "risk-", "://a:", "AKIA", "_"])
def test_redaction_is_linear_on_a_repeated_prefix(unit: str) -> None:
    started = time.monotonic()

    redact(unit * 40_000)

    assert time.monotonic() - started < 2.0


_VALUE = "Zq9Xw8Vu7Ts6Rr5Qp4On3Ml2Kj1"


@pytest.mark.parametrize(
    "text",
    [
        f"glpat-{_VALUE}",
        f"AIza{_VALUE}abcdefgh",
        f"npm_{_VALUE}{_VALUE}",
        f"hf_{_VALUE}",
        f"sk_live_{_VALUE}",
        "ASIA" + _VALUE.upper()[:16],
        f"eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.{_VALUE}",
        f"mysql --password {_VALUE} db",
        f"tool --api-key '{_VALUE}' run",
        f"curl -u bob:{_VALUE} https://example.com",
        f"curl --user 'bob:{_VALUE}' https://example.com",
        f"'secret' => '{_VALUE}'",
        f"password: |\n  {_VALUE}\nname: x",
    ],
)
def test_redact_knows_common_key_shapes_and_flags(text: str) -> None:
    """GIVEN a credential in a common shape WHEN redacted THEN it is gone."""
    result = redact(text)
    assert _VALUE[:12].lower() not in result.lower()


@pytest.mark.parametrize(
    "text",
    [
        "run it with --token-limit 4000 and look",
        "the --password flag is required",
        "sort -u names.txt",
        "docker run -u 1000:1000 image",
        "npm_config_cache is a setting",
    ],
)
def test_redact_leaves_flags_without_a_secret_alone(text: str) -> None:
    """GIVEN a similar-looking command WHEN redacted THEN it is unchanged."""
    assert redact(text) == text
