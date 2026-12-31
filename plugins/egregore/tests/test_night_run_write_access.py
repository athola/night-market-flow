"""The implementer is a named provider with write access in the item's worktree."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import handoff_gate
import night_run
import pytest

from tests.test_handoff_gate import GOOD_HANDOFF, write_item
from tests.test_night_run import HANDOFF, FakeRunner, task


def _gate(tmp_path: Path, body: str) -> handoff_gate.GateResult:
    item = write_item(tmp_path, **{"handoff.md": body})
    return handoff_gate.check_item(item)


def _dispatch(tmp_path: Path, handoff: handoff_gate.Handoff) -> FakeRunner:
    runner = FakeRunner({"pytest -q": (0, "1 passed")})
    night_run.run_task(
        task(), handoff, tmp_path, runner, babysitter=lambda **_: ("PASS", "", "")
    )
    return runner


@pytest.mark.parametrize("provider", ["antigravity", "codex", "glm"])
def test_the_named_provider_is_given_write_access(
    tmp_path: Path, provider: str
) -> None:
    handoff = replace(HANDOFF, implementer={"provider": provider})

    runner = _dispatch(tmp_path, handoff)

    argv = next(a for a in runner.argv if "delegation_executor" in " ".join(a))
    assert argv[2] == provider
    assert "--write" in argv


def test_conjure_is_found_beside_egregore_and_not_in_the_target(
    tmp_path: Path,
) -> None:
    """The work item's repository is rarely a night-market checkout."""
    runner = _dispatch(tmp_path, replace(HANDOFF, implementer={"provider": "codex"}))

    argv = next(a for a in runner.argv if "delegation_executor" in " ".join(a))
    assert Path(argv[1]).is_absolute()
    assert Path(argv[1]).is_file()


def test_a_missing_conjure_fails_setup_by_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(night_run, "sibling_plugin_dir", lambda *_: None)
    runner = FakeRunner({})

    result = night_run.run_item(
        replace(HANDOFF, implementer={"provider": "codex"}),
        [task()],
        tmp_path,
        runner,
        babysitter=lambda **_: ("PASS", "", ""),
    )

    assert result.status == "setup_failed"
    assert "conjure@night-market-flow" in result.reason
    assert runner.calls == []


@pytest.mark.parametrize("declared", ["provider: auto", "provider: ''", "model: small"])
def test_the_gate_asks_for_a_named_provider(tmp_path: Path, declared: str) -> None:
    result = _gate(tmp_path, GOOD_HANDOFF.replace("provider: codex", declared))

    problem = next(p for p in result.problems if "implementer.provider" in p)
    assert "provider: codex" in problem


def test_the_shipped_template_is_told_what_to_write(tmp_path: Path) -> None:
    templates = Path(__file__).resolve().parent.parent / "templates" / "handoff"
    handoff = (templates / "handoff.md").read_text()

    assert "provider: auto" not in handoff


def test_a_worktree_that_is_the_repository_itself_is_refused(tmp_path: Path) -> None:
    """A write run there would edit the operator's own checkout."""
    with pytest.raises(ValueError, match="worktree"):
        night_run._item_worktree(tmp_path, "NS-001", ".")


@pytest.mark.parametrize(
    ("env", "config"),
    [("off", None), (None, '{"enabled": false}'), (None, "not json")],
)
def test_the_delegation_off_switch_stops_a_named_provider(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    env: str | None,
    config: str | None,
) -> None:
    """Conjure reads the switch for ``auto`` only, so the night run must."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CONJURE_DELEGATION", raising=False)
    if env:
        monkeypatch.setenv("CONJURE_DELEGATION", env)
    if config:
        path = tmp_path / ".claude/hooks/delegation/config.json"
        path.parent.mkdir(parents=True)
        path.write_text(config)
    runner = FakeRunner({})

    result = night_run.run_item(
        replace(HANDOFF, implementer={"provider": "codex"}),
        [task()],
        tmp_path,
        runner,
        babysitter=lambda **_: ("PASS", "", ""),
    )

    assert result.status == "setup_failed"
    assert "delegation is off" in result.reason
    assert runner.calls == []


def test_a_retired_fallback_key_is_named(tmp_path: Path) -> None:
    body = GOOD_HANDOFF.replace(
        "provider: codex", "provider: codex\n  allow_on_plan_fallback: true"
    )

    result = _gate(tmp_path, body)

    assert any("allow_on_plan_fallback" in problem for problem in result.problems)
