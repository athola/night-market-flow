"""The budget reports its own status, so a session does not work it out.

An agent did this before. Its file named ``tokens_used``, ``token_limit`` and
``rate_limit_count``. ``budget.json`` has none of them and egregore knows no
limit. Run as deployed on 2026-12-28, the agent answered with a status of
its own ("unknown") and twice called an expired cooldown active, having read
the date from its context instead of the clock.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from budget import Budget, budget_status, main, save_budget

ROOT = Path(__file__).parents[1]
NOW = datetime(2026, 12, 28, 12, tzinfo=timezone.utc)


def _at(minutes: int, hours_east: int = 0) -> str:
    zone = timezone(timedelta(hours=hours_east))
    return (NOW + timedelta(minutes=minutes)).astimezone(zone).isoformat()


@pytest.mark.parametrize("until", [None, _at(-1), _at(-600, 9)])
def test_no_active_cooldown_is_ok_and_claims_no_utilization(until) -> None:
    status = budget_status(Budget(cooldown_until=until), now=NOW)
    assert status["status"] == "ok"
    assert status["cooldown_active"] is False
    assert status["utilization_pct"] is None
    assert status["tokens_remaining"] is None


@pytest.mark.parametrize("until", [_at(1), _at(90, -7), "next tuesday"])
def test_active_or_unreadable_cooldown_is_exhausted(until) -> None:
    status = budget_status(Budget(cooldown_until=until), now=NOW)
    assert status["status"] == "exhausted"
    assert status["cooldown_active"] is True
    assert status["cooldown_until"] == until


@pytest.mark.parametrize(
    ("used", "expected"),
    [
        (0, "ok"),
        (599, "ok"),
        (600, "warning"),
        (799, "warning"),
        (800, "critical"),
        (949, "critical"),
        (950, "exhausted"),
        (1200, "exhausted"),
    ],
)
def test_a_given_limit_sets_the_status_at_each_boundary(used, expected) -> None:
    status = budget_status(
        Budget(estimated_tokens_used=used), now=NOW, token_limit=1000
    )
    assert status["status"] == expected
    assert status["tokens_remaining"] == max(0, 1000 - used)


def test_command_prints_the_status_of_a_saved_budget(tmp_path, capsys) -> None:
    path = tmp_path / "budget.json"
    save_budget(Budget(estimated_tokens_used=700), path)
    assert main(["status", str(path), "--token-limit", "1000"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert (printed["status"], printed["utilization_pct"]) == ("warning", 70.0)


def test_a_missing_budget_file_is_an_error_not_a_clean_bill(tmp_path, capsys) -> None:
    assert main(["status", str(tmp_path / "absent.json")]) == 1
    assert "absent.json" in capsys.readouterr().err


@pytest.mark.parametrize("limit", ["0", "-5"])
def test_a_limit_that_cannot_be_divided_by_is_refused(tmp_path, limit) -> None:
    with pytest.raises(SystemExit):
        main(["status", str(tmp_path / "b.json"), "--token-limit", limit])


def test_command_runs_from_another_folder_as_the_loop_runs_it(tmp_path) -> None:
    save_budget(Budget(), tmp_path / ".egregore/budget.json")
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts/budget.py"), "status"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(done.stdout)["status"] == "ok"


def test_the_loop_checks_the_cooldown_before_it_invokes_a_skill() -> None:
    """The protocol asked for this and the numbered steps never did it."""
    text = (ROOT / "skills/summon-playbook/SKILL.md").read_text(encoding="utf-8")
    step = text.split("### 4. Invoke the skill\n", 1)[1].split("\n### 5.", 1)[0]
    command = step.index('python3 "${CLAUDE_PLUGIN_ROOT}/scripts/budget.py" status')
    assert command < step.index("Call `Skill()`")
    named = set(re.findall(r"`([a-z]+(?:_[a-z]+)+)`", step))
    assert "cooldown_active" in named
    assert "no budget file" in step
    assert named <= set(budget_status(Budget(), now=NOW))
