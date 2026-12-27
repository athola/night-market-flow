"""The hook fuzzer reports what it cannot see, and touches nothing outside.

A search that finds no bug and a search that cannot find one print the same
line, so each way the runner could go blind has to end in exit 2.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tests.hook_decisions import fuzz

ROOT = Path(__file__).resolve().parents[1]


def _campaign(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "tests/hook_decisions/fuzz.py", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def test_a_name_that_matches_no_hook_is_an_error() -> None:
    result = _campaign("--only", "no-such-hook")
    assert result.returncode == 2
    assert "no registered hook matches" in result.stderr


def test_a_campaign_reports_its_seed_and_runs() -> None:
    result = _campaign(
        "--only", "vow_no_emoji_commits", "--seconds", "1", "--seed", "3"
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "seed 3: 0 findings" in result.stdout


@pytest.mark.parametrize(
    ("bug", "repaired", "problem"),
    [
        ("None.hidden", "pass", "('hidden', 'AttributeError', False)"),
        ("command.missing()", "pass", "('uncaught', 'AttributeError', False)"),
        ("raw[-TAIL_BYTES:]", 'b"0"', "('uncaught', 'JSONDecodeError', True)"),
    ],
)
def test_a_planted_bug_that_goes_unreported_is_named(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    bug: str,
    repaired: str,
    problem: str,
) -> None:
    """Take one bug out of the canary: the runner must miss exactly that one."""
    assert bug in fuzz.CANARY
    monkeypatch.setattr(fuzz, "CANARY", fuzz.CANARY.replace(bug, repaired))
    assert fuzz.blind_spots(tmp_path) == [f"missed a planted bug: {problem}"]


def test_a_blind_runner_exits_2_before_it_fuzzes_a_hook(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(fuzz, "blind_spots", lambda scratch: ["missed a planted bug"])
    monkeypatch.setattr(fuzz, "fuzz", lambda *args, **kwargs: pytest.fail("fuzzed"))
    assert fuzz.main(["--seconds", "0"]) == 2
    assert "missed a planted bug" in capsys.readouterr().err


def test_every_registered_python_hook_is_a_target() -> None:
    hooks = {target.hook for target in fuzz.targets(ROOT)}
    assert {
        "plugins/imbue/hooks/vow_no_hook_bypass.py",
        "plugins/memory-palace/hooks/web_research_handler.py",
        "plugins/leyline/hooks/noqa_guard.py",
    } <= hooks
