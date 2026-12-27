"""What reaches the caller when a delegate refused, stopped or answered at length."""

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "scripts"))

from delegation_executor import (  # noqa: E402 - sys.path set above
    Delegator,
    _failure_reason,
    _print_result,
)
from delegation_services import ServiceConfig  # noqa: E402 - sys.path set above

AGY_REFUSED = json.dumps(
    {
        "conversation_id": "c8d325f7",
        "status": "SUCCESS",
        "response": "",
        "usage": {"total_tokens": 26879},
        "denied_actions": [{"action": "command", "display_name": "Bash"}],
    }
)


def _claude(answer: str, **extra: object) -> str:
    return json.dumps(
        {
            "subtype": "success",
            "is_error": False,
            "result": answer,
            "session_id": "9a72dfbf",
            "usage": {"input_tokens": 4, "output_tokens": 339},
            **extra,
        }
    )


@pytest.fixture
def delegator(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Delegator:
    """Build a delegator with one enveloped service per dialect."""
    monkeypatch.setenv("ZAI_API_KEY", "test-value")
    made = Delegator(config_dir=tmp_path)
    made.services["agyish"] = ServiceConfig(
        name="agyish", command="agyish", auth_method="none", envelope="agy"
    )
    return made


def _run(delegator: Delegator, service: str, stdout: str, **kwargs):
    code, stderr = kwargs.pop("code", 0), kwargs.pop("stderr", "")
    done = SimpleNamespace(returncode=code, stdout=stdout, stderr=stderr)
    with patch("subprocess.run", return_value=done) as spawned:
        result = delegator.execute(service, "do it", **kwargs)
    return result, spawned.call_args.args[0]


class TestEnvelopedExecution:
    """A CLI's own report decides success, over its exit code."""

    def test_glm_asks_for_json_and_hands_back_text(self, delegator) -> None:
        """Given no requested format, then the envelope never reaches the caller."""
        result, argv = _run(delegator, "glm", _claude("pong"))

        assert argv[argv.index("--output-format") + 1] == "json"
        assert (result.success, result.stdout) == (True, "pong")
        assert (result.session_id, result.tokens_used) == ("9a72dfbf", 343)

    def test_an_explicit_format_leaves_stdout_as_the_cli_wrote_it(
        self, delegator
    ) -> None:
        """Given a caller who asked for a format, then nothing is unwrapped."""
        raw = _claude("pong")
        result, argv = _run(delegator, "glm", raw, options={"output_format": "json"})

        assert result.stdout == raw
        assert argv.count("--output-format") == 1

    def test_a_refusal_with_no_answer_is_a_failure_at_exit_zero(
        self, delegator
    ) -> None:
        """Given agy's captured refusal, then "Success" is not what is reported."""
        result, _ = _run(delegator, "agyish", AGY_REFUSED)

        assert not result.success
        assert result.denied_actions == ("Bash",)
        assert "Bash" in result.stderr

    def test_a_refusal_beside_an_answer_is_an_answer_with_a_flag(
        self, delegator, capsys
    ) -> None:
        """Given text and a refused tool, then both reach the caller."""
        payload = _claude("I could not write.", permission_denials=[{"tool_name": "W"}])
        result, _ = _run(delegator, "glm", payload)
        _print_result(result)

        printed = capsys.readouterr()
        assert "I could not write." in printed.out
        assert "Tools refused: W" in printed.err

    def test_a_result_that_calls_itself_an_error_fails_at_exit_zero(
        self, delegator
    ) -> None:
        """Given is_error at exit 0, then the message becomes the reason."""
        result, _ = _run(delegator, "glm", _claude("API Error: 529", is_error=True))

        assert not result.success
        assert _failure_reason(result) == "exit 0: API Error: 529"

    def test_a_real_error_exit_keeps_its_own_stderr(self, delegator) -> None:
        """Given a crash with no envelope, then stderr still names the cause."""
        result, _ = _run(delegator, "glm", "", code=1, stderr="unknown option")

        assert _failure_reason(result) == "exit 1: unknown option"


class TestNothingUsefulIsDropped:
    """The parts of a run a caller needs survive the trip."""

    def test_an_empty_answer_reports_what_stderr_said(self, delegator) -> None:
        """Given exit 0, no stdout and a stderr line, then the line is the reason."""
        result, _ = _run(delegator, "gemini", "", stderr="tool auto-denied\nmore")

        assert _failure_reason(result) == (
            "exit 0 with an empty answer: tool auto-denied"
        )

    @pytest.mark.parametrize("partial", [b"half an ans", "half an ans", None])
    def test_a_timeout_keeps_the_partial_output(
        self, delegator, partial, capsys
    ) -> None:
        """Given text before the kill, then it is returned and printed."""
        expired = subprocess.TimeoutExpired("gemini", 5, output=partial)
        with patch("subprocess.run", side_effect=expired):
            result = delegator.execute("gemini", "do it", timeout=5)
        _print_result(result)

        assert result.exit_code == 124
        assert result.stdout == ("half an ans" if partial else "")
        assert ("half an ans" in capsys.readouterr().out) is bool(partial)


@pytest.mark.parametrize(
    "fields", [{"envelope": "nope"}, {"envelope": "agy", "output_format_flag": None}]
)
def test_an_envelope_the_executor_cannot_request_is_refused(fields) -> None:
    """Given an unknown dialect or no flag to ask with, then construction fails."""
    with pytest.raises(ValueError, match="envelope"):
        ServiceConfig(name="x", command="x", auth_method="none", **fields)
