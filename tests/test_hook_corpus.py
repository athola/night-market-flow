"""Inputs that once crashed a hook are replayed on every run.

Each file in ``tests/hook_decisions/corpus`` is one input the fuzzer
(``make fuzz-hooks``) found, cut down by hand. A hook that raises says
nothing on stdout, and Claude Code carries on as if it had agreed, so a
crash is a guard that did not run. The random search stays out of CI. What
it found does not.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.hook_decisions import fuzz

CASES = sorted((Path(__file__).parent / "hook_decisions" / "corpus").glob("*.json"))


@pytest.mark.parametrize("path", CASES, ids=lambda path: path.stem)
def test_a_saved_input_no_longer_crashes_its_hook(path: Path) -> None:
    assert fuzz.replay(json.loads(path.read_text(encoding="utf-8"))) == []


def test_the_replay_reports_a_hook_that_crashes(tmp_path: Path) -> None:
    """Without this, a harness that sees nothing would pass every case."""
    assert fuzz.blind_spots(tmp_path) == []
