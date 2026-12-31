"""The verdict in the envelope ``claude --json-schema`` prints."""

from __future__ import annotations

import json
import sys
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parents[2] / "hooks"
if str(HOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(HOOKS_DIR))

import double_shot_latte as dsl  # noqa: E402 - sys.path adjusted above


def test_verdict_is_read_from_structured_output() -> None:
    """``result`` is prose here, and the schema object sits beside it."""
    envelope = json.dumps(
        {
            "type": "result",
            "result": "Done.",
            "structured_output": {"should_continue": True, "reasoning": "tests next"},
        }
    )

    assert dsl._parse_verdict(envelope) == (True, "LLM second shot: tests next")
