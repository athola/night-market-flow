"""record_skill_improvement.py called in-process.

The subprocess tests in ``test_record_skill_improvement.py`` prove the CLI
end to end but are invisible to coverage and to a debugger. These call the
functions directly, pinning each branch of ref derivation, metric reading
and the queue handoff.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from abstract.improvement_memory import ImprovementMemory
from abstract.improvement_queue import ImprovementQueue
from abstract.skill_versioning import SkillVersionManager

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from record_skill_improvement import (  # noqa: E402 - needs the path above
    current_metrics,
    main,
    skill_ref_for,
)

SKILL = "demo:widget"
# Worst five-run window rate 0.4: gap 0.6.
CRITICAL = [1, 0, 0, 0, 1]


@pytest.fixture
def claude_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point every claude-home lookup at a throwaway directory."""
    home = tmp_path / "home"
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setenv("CLAUDE_HOME", str(home))
    return home


def _skill_file(root: Path) -> Path:
    skill_file = root / "plugins" / "demo" / "skills" / "widget" / "SKILL.md"
    skill_file.parent.mkdir(parents=True)
    skill_file.write_text("---\nname: widget\ndescription: 'Demo.'\n---\n\n# W\n")
    return skill_file


def _seed_history(home: Path, accuracies: list[int] = CRITICAL) -> None:
    logs = home / "skills" / "logs"
    logs.mkdir(parents=True)
    (logs / ".history.json").write_text(
        json.dumps({SKILL: {"accuracies": accuracies, "durations": []}})
    )


def _queue(home: Path) -> ImprovementQueue:
    return ImprovementQueue(home / "skills" / "improvement-queue.json")


def _write_manifest(root: Path, text: str) -> None:
    manifest = root / "plugins" / "demo" / ".claude-plugin" / "plugin.json"
    manifest.parent.mkdir()
    manifest.write_text(text)


@pytest.mark.unit
def test_skill_ref_is_none_when_file_is_not_named_skill_md(tmp_path: Path) -> None:
    """GIVEN a file under skills/<name>/ not called SKILL.md
    WHEN the ref is derived
    THEN no ref is returned.
    """
    other = tmp_path / "demo" / "skills" / "widget" / "NOTES.md"
    other.parent.mkdir(parents=True)
    other.write_text("x")

    assert skill_ref_for(other) is None


@pytest.mark.unit
def test_skill_ref_is_none_when_parent_directory_is_not_skills(
    tmp_path: Path,
) -> None:
    """GIVEN a SKILL.md whose grandparent is not named skills
    WHEN the ref is derived
    THEN no ref is returned.
    """
    stray = tmp_path / "demo" / "other" / "widget" / "SKILL.md"
    stray.parent.mkdir(parents=True)
    stray.write_text("x")

    assert skill_ref_for(stray) is None


@pytest.mark.unit
def test_skill_ref_falls_back_to_plugin_directory_name_without_manifest(
    tmp_path: Path,
) -> None:
    """GIVEN a plugin with no plugin.json
    WHEN the ref is derived
    THEN the plugin directory name stands in for the manifest name.
    """
    assert skill_ref_for(_skill_file(tmp_path)) == "demo:widget"


@pytest.mark.unit
def test_skill_ref_prefers_manifest_name_over_directory_name(tmp_path: Path) -> None:
    """GIVEN a manifest whose name differs from the directory
    WHEN the ref is derived
    THEN the manifest name wins.
    """
    skill_file = _skill_file(tmp_path)
    _write_manifest(tmp_path, '{"name": "renamed"}')

    assert skill_ref_for(skill_file) == "renamed:widget"


@pytest.mark.unit
def test_skill_ref_ignores_manifest_that_is_not_an_object(tmp_path: Path) -> None:
    """GIVEN a plugin.json holding a JSON list
    WHEN the ref is derived
    THEN the directory name is used instead of crashing.
    """
    skill_file = _skill_file(tmp_path)
    _write_manifest(tmp_path, "[1, 2]")

    assert skill_ref_for(skill_file) == "demo:widget"


@pytest.mark.unit
def test_current_metrics_is_none_without_history_file(claude_home: Path) -> None:
    """GIVEN no history file
    WHEN metrics are read
    THEN None is returned.
    """
    assert current_metrics(SKILL) is None


@pytest.mark.unit
def test_current_metrics_is_none_when_history_is_not_an_object(
    claude_home: Path,
) -> None:
    """GIVEN a history file holding a JSON list
    WHEN metrics are read
    THEN None is returned.
    """
    logs = claude_home / "skills" / "logs"
    logs.mkdir(parents=True)
    (logs / ".history.json").write_text("[1]")

    assert current_metrics(SKILL) is None


@pytest.mark.unit
def test_current_metrics_is_none_when_skill_has_no_accuracies(
    claude_home: Path,
) -> None:
    """GIVEN history that names the skill with an empty accuracy list
    WHEN metrics are read
    THEN None is returned.
    """
    _seed_history(claude_home, [])

    assert current_metrics(SKILL) is None


@pytest.mark.unit
def test_current_metrics_reports_rate_gap_and_run_count(claude_home: Path) -> None:
    """GIVEN five recorded runs
    WHEN metrics are read
    THEN success rate, gap, baseline gap and run count come from them.
    """
    _seed_history(claude_home)

    assert current_metrics(SKILL) == {
        "success_rate": pytest.approx(0.4),
        "stability_gap": pytest.approx(0.6),
        "window_baseline_gap": pytest.approx(0.6),
        "run_count": 5,
        "recent_passes": 2,
    }


@pytest.mark.unit
def test_current_metrics_baseline_window_covers_only_the_last_eval_target_runs(
    claude_home: Path,
) -> None:
    """GIVEN a bad stretch older than the evaluation window
    WHEN metrics are read
    THEN the baseline gap ignores it while the overall gap sees it.
    """
    _seed_history(claude_home, [1] * 5 + [0, 0, 0, 1, 1] + [1] * 10)

    metrics = current_metrics(SKILL)

    assert metrics is not None
    assert metrics["window_baseline_gap"] == pytest.approx(0.0)
    assert metrics["stability_gap"] > 0.0


@pytest.mark.unit
def test_main_versions_and_opens_window_for_queued_skill(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """GIVEN a queued skill with history
    WHEN main runs
    THEN the version is bumped and an evaluation window opens.
    """
    skill_file = _skill_file(tmp_path)
    _seed_history(claude_home)
    _queue(claude_home).flag_skill(SKILL, 0.6, "exec-1")

    code = main([str(skill_file), "--summary", "added examples"])

    entry = _queue(claude_home).skills[SKILL]
    assert code == 0
    assert entry.status == "evaluating"
    assert entry.eval_history_start == len(CRITICAL)
    assert "evaluating against baseline gap 0.60" in capsys.readouterr().out


@pytest.mark.unit
def test_main_skips_window_when_queue_file_is_missing(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """GIVEN history but no queue file
    WHEN main runs
    THEN no queue file is created.
    """
    skill_file = _skill_file(tmp_path)
    _seed_history(claude_home)

    code = main([str(skill_file), "--summary", "x"])

    assert code == 0
    assert "not in the improvement queue" in capsys.readouterr().out
    assert not (claude_home / "skills" / "improvement-queue.json").exists()


@pytest.mark.unit
def test_main_skips_window_when_skill_is_absent_from_existing_queue(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """GIVEN a queue that tracks a different skill
    WHEN main runs
    THEN this skill is not added to the queue.
    """
    skill_file = _skill_file(tmp_path)
    _seed_history(claude_home)
    _queue(claude_home).flag_skill("demo:other", 0.6, "exec-1")

    code = main([str(skill_file), "--summary", "x"])

    assert code == 0
    assert "not in the improvement queue" in capsys.readouterr().out
    assert SKILL not in _queue(claude_home).skills


@pytest.mark.unit
def test_main_reports_no_history_and_leaves_queue_entry_untouched(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """GIVEN a queued skill with no execution history
    WHEN main runs
    THEN it stays in monitoring and the output says why.
    """
    skill_file = _skill_file(tmp_path)
    _queue(claude_home).flag_skill(SKILL, 0.6, "exec-1")

    code = main([str(skill_file), "--summary", "x"])

    assert code == 0
    assert "no execution history" in capsys.readouterr().out
    assert _queue(claude_home).skills[SKILL].status == "monitoring"


@pytest.mark.unit
def test_main_rejects_path_outside_a_skills_tree_before_editing_it(
    tmp_path: Path, claude_home: Path
) -> None:
    """GIVEN a SKILL.md outside <plugin>/skills/<skill>/
    WHEN main runs
    THEN argparse exits 2 and the file is unchanged.
    """
    stray = tmp_path / "SKILL.md"
    stray.write_text("---\nname: stray\n---\n")

    with pytest.raises(SystemExit) as excinfo:
        main([str(stray), "--summary", "x"])

    assert excinfo.value.code == 2
    assert stray.read_text() == "---\nname: stray\n---\n"


@pytest.mark.unit
def test_main_requires_a_summary(tmp_path: Path, claude_home: Path) -> None:
    """GIVEN no --summary
    WHEN main runs
    THEN argparse exits 2 and the version is not bumped.
    """
    skill_file = _skill_file(tmp_path)

    with pytest.raises(SystemExit) as excinfo:
        main([str(skill_file)])

    assert excinfo.value.code == 2
    assert SkillVersionManager(skill_file).current_version == "1.0.0"


@pytest.mark.unit
def test_version_history_baseline_holds_rate_and_gap_but_not_window_bookkeeping(
    tmp_path: Path, claude_home: Path
) -> None:
    """GIVEN a skill with history
    WHEN main bumps its version
    THEN the recorded baseline has success_rate and stability_gap only.
    """
    skill_file = _skill_file(tmp_path)
    _seed_history(claude_home)

    main([str(skill_file), "--summary", "x"])

    recorded = SkillVersionManager(skill_file).frontmatter["adaptation"][
        "version_history"
    ][-1]["baseline_metrics"]
    assert set(recorded) == {"success_rate", "stability_gap"}


@pytest.mark.unit
@pytest.mark.parametrize(
    ("history", "warned"), [([1] * 20, True), (CRITICAL * 4, False)]
)
def test_main_says_when_the_window_cannot_show_a_gain(
    tmp_path: Path,
    claude_home: Path,
    capsys: pytest.CaptureFixture[str],
    history: list[int],
    warned: bool,
) -> None:
    """GIVEN a skill whose recent runs nearly all passed
    WHEN main opens the window
    THEN it says ten more passes would prove nothing.
    """
    skill_file = _skill_file(tmp_path)
    _seed_history(claude_home, history)
    _queue(claude_home).flag_skill(SKILL, 0.6, "exec-1")

    main([str(skill_file), "--summary", "x"])

    assert ("can only catch a loss" in capsys.readouterr().out) is warned


def _pairs_file(root: Path, rows: object) -> Path:
    path = root / "pairs.json"
    path.write_text(json.dumps(rows))
    return path


def _task(name: str, before: bool, after: bool, seen: bool = False) -> dict:
    return {"task": name, "before": before, "after": after, "seen": seen}


@pytest.mark.unit
def test_pairs_are_judged_on_unseen_tasks_and_stored(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """GIVEN five gains on unseen tasks, and seen tasks that all got worse
    WHEN main records them
    THEN the verdict is a gain and the seen tasks do not count.
    """
    rows = [_task(f"new-{i}", False, True) for i in range(5)]
    rows += [_task("same", True, True)]
    rows += [_task(f"seen-{i}", True, False, seen=True) for i in range(9)]

    code = main(
        [str(_skill_file(tmp_path)), "--summary", "x"]
        + ["--pairs", str(_pairs_file(tmp_path, rows))]
    )

    assert code == 0
    assert "paired comparison gain" in capsys.readouterr().out
    (outcome,) = ImprovementMemory(
        claude_home / "skills" / "improvement_memory.json"
    ).get_effective_strategies(SKILL)
    assert outcome["evidence"] == "5 gained and 0 lost of 6 unseen tasks"
    assert outcome["before_score"] == pytest.approx(1 / 6)
    assert outcome["after_score"] == pytest.approx(1.0)


@pytest.mark.unit
def test_a_task_the_edit_broke_is_named_even_when_the_total_rose(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = [_task(f"new-{i}", False, True) for i in range(9)]
    rows.append(_task("rename a hook", True, False))

    main(
        [str(_skill_file(tmp_path)), "--summary", "x"]
        + ["--pairs", str(_pairs_file(tmp_path, rows))]
    )

    out = capsys.readouterr().out
    assert "paired comparison gain" in out
    assert "passed before and fails now: rename a hook" in out


@pytest.mark.unit
@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ({"task": "a"}, "expected a JSON list"),
        ([{"task": "a", "before": False, "after": True}], "true/false"),
        ([_task("a", False, True), _task("a", False, True)], "listed twice"),
        ([_task("a", False, True, seen=True)], "every task was seen"),
        ([], "every task was seen"),
    ],
)
def test_a_bad_pairs_file_changes_nothing(
    tmp_path: Path,
    claude_home: Path,
    capsys: pytest.CaptureFixture[str],
    rows: object,
    message: str,
) -> None:
    skill_file = _skill_file(tmp_path)

    with pytest.raises(SystemExit) as excinfo:
        main(
            [str(skill_file), "--summary", "x"]
            + ["--pairs", str(_pairs_file(tmp_path, rows))]
        )

    assert excinfo.value.code == 2
    assert message in capsys.readouterr().err
    assert SkillVersionManager(skill_file).current_version == "1.0.0"
    assert not (claude_home / "skills" / "improvement_memory.json").exists()


def _record_pairs(root: Path, skill_file: Path, rows: list[dict]) -> int:
    return main(
        [str(skill_file), "--summary", "x", "--pairs", str(_pairs_file(root, rows))]
    )


@pytest.mark.unit
def test_a_task_judges_a_skill_only_once(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """GIVEN five tasks that already judged one edit
    WHEN a second edit gains on those five and one new task
    THEN only the new task counts, and the output says so.
    """
    skill_file = _skill_file(tmp_path)
    old = [_task(f"t-{i}", False, i < 2) for i in range(5)]
    _record_pairs(tmp_path, skill_file, old)
    capsys.readouterr()

    again = [_task(f"t-{i}", False, True) for i in range(5)]
    code = _record_pairs(tmp_path, skill_file, [*again, _task("new", False, True)])

    out = capsys.readouterr().out
    assert code == 0
    assert "unproven: 1 gained and 0 lost of 1 unseen tasks" in out
    assert "5 tasks already judged this skill and do not count" in out


@pytest.mark.unit
def test_a_comparison_with_only_spent_tasks_is_refused(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    skill_file = _skill_file(tmp_path)
    rows = [_task(f"t-{i}", False, True) for i in range(5)]
    _record_pairs(tmp_path, skill_file, rows)
    version = SkillVersionManager(skill_file).current_version

    with pytest.raises(SystemExit) as excinfo:
        _record_pairs(tmp_path, skill_file, rows)

    assert excinfo.value.code == 2
    assert "earlier comparison" in capsys.readouterr().err
    assert SkillVersionManager(skill_file).current_version == version


@pytest.mark.unit
def test_an_edit_that_lost_is_remembered_but_not_adopted(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """GIVEN a queued skill and an edit that broke five unseen tasks
    WHEN main records it
    THEN it fails, and neither a version nor a window is created for it.
    """
    skill_file = _skill_file(tmp_path)
    original = skill_file.read_text()
    _seed_history(claude_home)
    _queue(claude_home).flag_skill(SKILL, 0.6, "exec-1")

    code = _record_pairs(
        tmp_path, skill_file, [_task(f"t-{i}", True, False) for i in range(5)]
    )

    assert code == 1
    assert "restore the previous SKILL.md" in capsys.readouterr().out
    assert skill_file.read_text() == original
    assert _queue(claude_home).skills[SKILL].status == "monitoring"
    memory = ImprovementMemory(claude_home / "skills" / "improvement_memory.json")
    assert len(memory.get_failed_strategies(SKILL)) == 1


@pytest.mark.unit
def test_main_says_when_edits_keep_showing_no_gain(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """GIVEN three edits in a row with no gain
    WHEN the third is recorded
    THEN the output asks for a person, and it did not after the second.
    """
    skill_file = _skill_file(tmp_path)
    outputs = []
    for n in range(3):
        _record_pairs(tmp_path, skill_file, [_task(f"t-{n}", True, True)])
        outputs.append(capsys.readouterr().out)

    assert ["3 edits in a row" in out for out in outputs] == [False, False, True]


def test_drafts_raise_the_bar_and_the_tasks_are_still_spent(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The best of four with 7 gained and 1 lost is unproven, and is recorded."""
    skill_file = _skill_file(tmp_path)
    rows = [_task(f"t-{n}", False, True) for n in range(7)] + [_task("b", True, False)]
    args = [str(skill_file), "--summary", "x"]
    args += ["--pairs", str(_pairs_file(tmp_path, rows)), "--drafts", "4"]

    assert main(args) == 1

    out = capsys.readouterr().out
    assert "paired comparison unproven: best of 4 drafts, 7 gained and 1 lost" in out
    assert "not adopted" in out
    assert SkillVersionManager(skill_file).current_version == "1.0.0"
    memory = ImprovementMemory(claude_home / "skills" / "improvement_memory.json")
    assert memory.spent_tasks(SKILL) == {r["task"] for r in rows}


def test_drafts_below_one_are_refused(tmp_path: Path, claude_home: Path) -> None:
    skill_file = _skill_file(tmp_path)
    before = skill_file.read_text()
    pairs = str(_pairs_file(tmp_path, [_task("t", False, True)]))

    with pytest.raises(SystemExit):
        main([str(skill_file), "--summary", "x", "--pairs", pairs, "--drafts", "0"])

    assert skill_file.read_text() == before


def _kinds(name: str, before: list[str], after: list[str], seen: bool = False) -> dict:
    row = _task(name, not before, not after, seen)
    return {**row, "failed_before": before, "failed_after": after}


def test_a_kind_that_got_worse_stops_an_edit_whose_total_rose(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Twelve tasks fixed, but five that failed anyway now also break ``wrap``."""
    skill_file = _skill_file(tmp_path)
    rows = [_kinds(f"fixed-{n}", ["sentence"], []) for n in range(12)]
    rows += [_kinds(f"w-{n}", ["text"], ["text", "wrap"]) for n in range(5)]

    code = _record_pairs(tmp_path, skill_file, rows)

    out = capsys.readouterr().out
    assert code == 1
    assert "12 gained and 0 lost of 17 unseen tasks, wrap got worse" in out
    assert "sentence: 12 fixed and 0 broken" in out
    assert "wrap: 0 fixed and 5 broken, worse" in out
    assert "not adopted" in out
    assert SkillVersionManager(skill_file).current_version == "1.0.0"
    memory = ImprovementMemory(claude_home / "skills" / "improvement_memory.json")
    assert memory.get_effective_strategies(SKILL) == []


def test_kinds_are_counted_on_unseen_tasks_only(
    tmp_path: Path, claude_home: Path
) -> None:
    rows = [_kinds(f"fixed-{n}", ["sentence"], []) for n in range(5)]
    rows += [_kinds(f"s-{n}", ["text"], ["text", "wrap"], seen=True) for n in range(9)]

    assert _record_pairs(tmp_path, _skill_file(tmp_path), rows) == 0


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([{**_task("a", True, True), "failed_before": []}], "failed_after"),
        ([_kinds("a", ["x"], []), _task("b", False, True)], "every task or none"),
        ([{**_kinds("a", ["x"], []), "before": True}], "does not match"),
        ([{**_kinds("a", ["x"], []), "failed_before": "x"}], "list of names"),
    ],
)
def test_kinds_that_contradict_the_results_are_refused(
    tmp_path: Path,
    claude_home: Path,
    capsys: pytest.CaptureFixture[str],
    rows: list[dict],
    message: str,
) -> None:
    skill_file = _skill_file(tmp_path)
    before = skill_file.read_text()

    with pytest.raises(SystemExit):
        _record_pairs(tmp_path, skill_file, rows)

    assert message in capsys.readouterr().err
    assert skill_file.read_text() == before


def test_an_unproven_lean_says_what_would_settle_it(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = [_task(f"g-{n}", False, True) for n in range(20)]
    rows += [_task(f"l-{n}", True, False) for n in range(12)]
    rows += [_task(f"same-{n}", True, True) for n in range(68)]

    _record_pairs(tmp_path, _skill_file(tmp_path), rows)

    assert "leans to a gain" in capsys.readouterr().out


def test_an_even_result_claims_no_lean(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = [_task("a", False, True), _task("b", True, False)]

    _record_pairs(tmp_path, _skill_file(tmp_path), rows)

    assert "leans" not in capsys.readouterr().out


def test_a_stopped_edit_names_the_part_that_worked(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = [_kinds(f"fixed-{n}", ["sentence"], []) for n in range(12)]
    rows += [_kinds(f"w-{n}", ["text"], ["text", "wrap"]) for n in range(5)]

    _record_pairs(tmp_path, _skill_file(tmp_path), rows)

    assert "sentence improved: keep that part in the next draft" in (
        capsys.readouterr().out
    )


# -- agents ------------------------------------------------------------------


def _agent_file(root: Path) -> Path:
    agent = root / "plugins" / "demo" / "agents" / "widget.md"
    agent.parent.mkdir(parents=True)
    agent.write_text("---\nname: widget\nmodel: haiku\n---\n\n# W\n")
    return agent


def test_an_agent_is_recorded_like_a_skill(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    agent = _agent_file(tmp_path)
    rows = [_task(f"new-{i}", False, True) for i in range(5)]

    assert _record_pairs(tmp_path, agent, rows) == 0

    assert "demo:agents/widget: paired comparison gain" in capsys.readouterr().out
    assert agent.read_text().startswith("---\nname: widget\nmodel: haiku\nadaptation:")
    memory = ImprovementMemory(claude_home / "skills" / "improvement_memory.json")
    assert memory.spent_tasks("demo:agents/widget") == {r["task"] for r in rows}


def test_an_agent_and_a_skill_of_one_name_keep_separate_records(
    tmp_path: Path, claude_home: Path
) -> None:
    rows = [_task(f"new-{i}", False, True) for i in range(5)]
    _record_pairs(tmp_path, _skill_file(tmp_path), rows)

    # The skill used these tasks, and the agent has not.
    assert _record_pairs(tmp_path, _agent_file(tmp_path), rows) == 0


def test_an_agent_is_not_given_the_skills_run_history(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed_history(claude_home)

    main([str(_agent_file(tmp_path)), "--summary", "x"])

    assert "no execution history" in capsys.readouterr().out


# -- a person overrules a stop -----------------------------------------------


def _worse_wrap() -> list[dict]:
    rows = [_kinds(f"fixed-{n}", ["sentence"], []) for n in range(12)]
    return rows + [_kinds(f"w-{n}", ["text"], ["text", "wrap"]) for n in range(5)]


def _allow(root: Path, skill_file: Path, rows: list[dict], *kinds: str) -> int:
    args = [str(skill_file), "--summary", "x", "--pairs", str(_pairs_file(root, rows))]
    return main([*args, *(a for k in kinds for a in ("--allow-worse", k))])


def test_a_person_can_accept_a_rule_that_got_worse(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    skill_file = _skill_file(tmp_path)

    assert _allow(tmp_path, skill_file, _worse_wrap(), "wrap") == 0

    out = capsys.readouterr().out
    assert "paired comparison gain" in out
    assert "wrap got worse and was accepted" in out
    assert SkillVersionManager(skill_file).current_version == "1.1.0"


def test_accepting_one_rule_does_not_accept_another(
    tmp_path: Path, claude_home: Path
) -> None:
    rows = _worse_wrap()
    rows += [_kinds(f"b-{n}", ["text"], ["text", "blank"]) for n in range(5)]

    assert _allow(tmp_path, _skill_file(tmp_path), rows, "wrap") == 1


def test_accepting_a_rule_does_not_excuse_a_lower_total(
    tmp_path: Path, claude_home: Path
) -> None:
    rows = [_kinds(f"w-{n}", [], ["wrap"]) for n in range(6)]

    assert _allow(tmp_path, _skill_file(tmp_path), rows, "wrap") == 1


def test_a_rule_that_did_not_get_worse_cannot_be_accepted(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        _allow(tmp_path, _skill_file(tmp_path), _worse_wrap(), "warp")

    assert "'warp' did not get worse" in capsys.readouterr().err
