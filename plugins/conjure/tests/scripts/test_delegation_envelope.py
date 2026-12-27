"""What a headless CLI's own result says, against what its exit code says.

The payloads are captured output, trimmed: agy 1.6.4 and Claude Code on
2026-12-27, each asked for something it was not allowed to do. Both
exited 0 and reported success.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "scripts"))

from delegation_envelope import read_envelope  # noqa: E402 - sys.path set above

AGY_REFUSED = json.dumps(
    {
        "conversation_id": "c8d325f7",
        "status": "SUCCESS",
        "response": "",
        "num_turns": 1,
        "usage": {"input_tokens": 26644, "output_tokens": 235, "total_tokens": 26879},
        "denied_actions": [{"action": "command", "display_name": "Bash"}],
    }
)
AGY_ANSWERED = json.dumps(
    {
        "conversation_id": "b3a53e07",
        "status": "SUCCESS",
        "response": "AGY_READY\n",
        "usage": {"total_tokens": 27562},
    }
)
AGY_TIMED_OUT = json.dumps(
    {
        "conversation_id": "4c19b5cd",
        "status": "ERROR",
        "response": "Rivers are",
        "error": "print timeout after 2s with the turn still in progress; "
        "the response is partial",
        "usage": {"total_tokens": 0},
        "finished_reason": "print_timeout",
    }
)
CLAUDE_REFUSED = json.dumps(
    {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "session_id": "9a72dfbf",
        "result": "The Write call was refused.",
        "usage": {
            "input_tokens": 4,
            "cache_creation_input_tokens": 16637,
            "cache_read_input_tokens": 31863,
            "output_tokens": 339,
        },
        "permission_denials": [{"tool_name": "Write", "tool_input": {}}],
    }
)


class TestReadEnvelope:
    """The envelope separates "the run ended" from "the work was done"."""

    def test_an_answer_is_lifted_out_with_its_session_and_real_usage(self) -> None:
        """Given a completed agy run, then the caller gets text rather than JSON."""
        reading = read_envelope("agy", AGY_ANSWERED)

        assert reading.answer == "AGY_READY\n"
        assert reading.session_id == "b3a53e07"
        assert reading.tokens == 27562
        assert reading.denied == ()
        assert reading.failure is None

    @pytest.mark.parametrize(
        ("kind", "payload", "denied"),
        [("agy", AGY_REFUSED, ("Bash",)), ("claude", CLAUDE_REFUSED, ("Write",))],
    )
    def test_a_refused_tool_is_named_though_the_run_reports_success(
        self, kind: str, payload: str, denied: tuple[str, ...]
    ) -> None:
        """Given a success status over a refused tool, then the refusal survives."""
        assert read_envelope(kind, payload).denied == denied

    def test_repeated_refusals_of_one_tool_are_named_once(self) -> None:
        """Given three refusals of one tool, then it is listed once."""
        payload = json.loads(CLAUDE_REFUSED)
        payload["permission_denials"] *= 3

        assert read_envelope("claude", json.dumps(payload)).denied == ("Write",)

    def test_a_timed_out_run_keeps_its_partial_text_and_its_session(self) -> None:
        """Given agy's own timeout, then the text and the resume id are not lost."""
        reading = read_envelope("agy", AGY_TIMED_OUT)

        assert reading.answer == "Rivers are"
        assert reading.session_id == "4c19b5cd"
        assert "print timeout" in (reading.failure or "")

    @pytest.mark.parametrize("status", ["WAITING", "RUNNING", "CANCELED", None])
    def test_only_success_is_success_for_agy(self, status: str | None) -> None:
        """Given any other status, then the run failed even with text in hand."""
        payload = {"status": status, "response": "text"}

        assert read_envelope("agy", json.dumps(payload)).failure

    def test_claude_is_error_beats_a_success_subtype(self) -> None:
        """Given is_error over subtype success, then the run failed."""
        payload = json.loads(CLAUDE_REFUSED)
        payload["is_error"] = True

        assert read_envelope("claude", json.dumps(payload)).failure

    def test_claude_usage_counts_cached_tokens(self) -> None:
        """Given cached input, then the total is what the run processed."""
        assert read_envelope("claude", CLAUDE_REFUSED).tokens == 48843

    @pytest.mark.parametrize("payload", [AGY_ANSWERED, AGY_ANSWERED + "\n\n"])
    def test_a_warning_printed_ahead_of_the_result_is_skipped(
        self, payload: str
    ) -> None:
        """Given a hook's line on stdout first, then the answer is not lost."""
        reading = read_envelope("agy", f"hook: no stdin received\n{payload}")

        assert (reading.answer, reading.failure) == ("AGY_READY\n", None)

    def test_a_cut_result_is_not_replaced_by_an_earlier_one(self) -> None:
        """Given JSON quoted before a cut envelope, then the run still failed."""
        reading = read_envelope("agy", f"{AGY_ANSWERED}\n{AGY_REFUSED[:40]}")

        assert reading.failure

    @pytest.mark.parametrize("stdout", ["", "pong", '{"status": "SUC', "[1, 2]"])
    def test_a_missing_or_cut_envelope_is_a_failure_that_keeps_the_text(
        self, stdout: str
    ) -> None:
        """Given no readable result, then it is a nonresponse and never a pass."""
        reading = read_envelope("agy", stdout)

        assert reading.failure
        assert reading.answer == stdout
