#!/usr/bin/env python3
"""Version an improved skill and open its evaluation window (ADR-0006).

The skill-improver agent runs this after editing a SKILL.md. It bumps
the frontmatter ``adaptation`` version with the skill's current
stability gap as the baseline, then marks the skill ``evaluating`` in
the improvement queue. The homeostatic monitor hook counts the next
executions and closes the window: promoted when the runs show a gain,
rollback review when they show a loss, unproven otherwise.

The log records whether a skill loaded, which rarely fails, so most
windows cannot show a gain. ``--pairs FILE`` records a direct comparison
instead: a JSON list with one object per task, each run once with the old
skill and once with the new one::

    [{"task": "audit a hook", "before": false, "after": true, "seen": false}]

``seen`` marks a task the edit was written from. Those are left out of the
verdict, because an edit can fit them without helping anywhere else. So is
a task that judged an earlier edit of the same skill: the best of several
edits is partly lucky on the tasks that picked it (ADR-0042). When several
drafts ran on the same tasks, give the results of the best with
``--drafts N``, and it needs a stronger result to count as a gain.

A task can also name the rules it broke, as ``failed_before`` and
``failed_after`` lists (empty when it passed). Each rule is then judged on
its own, and one that got worse stops the edit even when the total rose.
``--allow-worse RULE`` records that a person accepted that damage.

An agent file, ``<plugin>/agents/<name>.md``, is recorded the same way. The
run log covers skills only, so an agent needs ``--pairs``.

An edit that shows a loss is remembered and not adopted: no version, no
window, exit code 1. So is the best of several drafts without a gain. A
result that leans to a gain says how many tasks would settle it.

Needs PyYAML, so run it under the plugin environment:
``uv run --directory plugins/abstract python scripts/record_skill_improvement.py``.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, NamedTuple

_PLUGIN = Path(__file__).resolve().parent.parent
for _path in (_PLUGIN / "src", _PLUGIN / "hooks"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from abstract.evidence import (
    Verdict,
    compare_pairs,
    gain_is_possible,
    tasks_needed,
)
from abstract.improvement_memory import ImprovementMemory, ImprovementOutcome
from abstract.improvement_queue import ImprovementQueue
from abstract.paths import (
    get_claude_home,
    get_improvement_queue_path,
    get_log_directory,
)
from abstract.skill_versioning import SkillVersionManager
from abstract.stdlib_helpers import safe_json_load
from shared.stability import RECENT_RUNS, stability_gap, stability_gap_since


class Pairs(NamedTuple):
    """Unseen tasks run with both versions, split by what changed."""

    tasks: tuple[str, ...]
    gained: list[str]
    lost: list[str]
    before_passes: int
    spent: int
    drafts: int
    kinds: dict[str, tuple[int, int]]
    accepted: frozenset[str]

    @property
    def verdict(self) -> Verdict:
        """What the tasks that changed support."""
        if not self.accepted.issuperset(self.worse_kinds):
            return "loss"
        return compare_pairs(len(self.gained), len(self.lost), self.drafts)

    @property
    def worse_kinds(self) -> list[str]:
        """Rules broken more often than fixed, beyond luck.

        Each is tested at the full 5%. Dividing it between the rules missed
        half the drafts that made line length worse (ADR-0042).
        """
        return [k for k, (g, b) in self.kinds.items() if compare_pairs(g, b) == "loss"]


def _check_kinds(rows: list[dict[str, Any]]) -> None:
    """ValueError unless the broken rules agree with each task's results."""
    keys = ("failed_before", "failed_after")
    if not any(k in row for row in rows for k in keys):
        return
    for row in rows:
        if not any(k in row for k in keys):
            raise ValueError("name the broken rules for every task or none")
        for key, result in zip(keys, ("before", "after")):
            names = row.get(key)
            if not isinstance(names, list) or not all(
                isinstance(n, str) for n in names
            ):
                raise ValueError(f"{key} must be a list of names: {row}")
            if row[result] is bool(names):
                raise ValueError(f"{key} does not match {result}: {row}")


def _count_kinds(rows: list[dict[str, Any]]) -> dict[str, tuple[int, int]]:
    """Tasks where each rule was fixed and where it was broken."""
    before = [set(row.get("failed_before", ())) for row in rows]
    after = [set(row.get("failed_after", ())) for row in rows]
    return {
        kind: (
            sum(kind in b and kind not in a for b, a in zip(before, after)),
            sum(kind in a and kind not in b for b, a in zip(before, after)),
        )
        for kind in sorted(set().union(*before, *after))
    }


def load_pairs(
    path: Path,
    spent: set[str],
    drafts: int = 1,
    accepted: frozenset[str] = frozenset(),
) -> Pairs:
    """Read a paired comparison; ValueError when it is not one.

    ``spent`` names the tasks that already judged an edit of this skill.
    ``drafts`` counts the edits that ran on these tasks. ``accepted`` names
    the rules a person has agreed to let get worse.
    """
    if drafts < 1:
        raise ValueError("--drafts must be 1 or more")
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise ValueError("expected a JSON list of tasks")
    for row in rows:
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("task"), str)
            or not all(
                isinstance(row.get(k), bool) for k in ("before", "after", "seen")
            )
        ):
            raise ValueError(
                f"each task needs a task name and true/false before, after, seen: {row}"
            )
    names = [row["task"] for row in rows]
    if len(set(names)) != len(names):
        raise ValueError("a task is listed twice: repeats are not separate evidence")
    _check_kinds(rows)
    unseen = [row for row in rows if not row["seen"] and row["task"] not in spent]
    if not unseen:
        raise ValueError(
            "no unseen task: every task was seen while writing the edit or "
            "used in an earlier comparison of this skill"
        )
    pairs = Pairs(
        tasks=tuple(row["task"] for row in unseen),
        gained=[r["task"] for r in unseen if r["after"] and not r["before"]],
        lost=[r["task"] for r in unseen if r["before"] and not r["after"]],
        before_passes=sum(r["before"] for r in unseen),
        spent=sum(row["task"] in spent for row in rows),
        drafts=drafts,
        kinds=_count_kinds(unseen),
        accepted=accepted,
    )
    for kind in sorted(accepted.difference(pairs.worse_kinds)):
        raise ValueError(f"--allow-worse: {kind!r} did not get worse")
    return pairs


def _memory_file() -> Path:
    return get_claude_home() / "skills" / "improvement_memory.json"


def _spent_tasks(skill_ref: str) -> set[str]:
    # Opening the memory creates its file, and a refused comparison must not.
    if not _memory_file().exists():
        return set()
    return ImprovementMemory(_memory_file()).spent_tasks(skill_ref)


def warn_when_stalled(skill_ref: str) -> None:
    """Say when a run of edits has shown no gain."""
    limit = ImprovementMemory.MAX_EDITS_WITHOUT_GAIN
    if (
        _memory_file().exists()
        and skill_ref in ImprovementMemory(_memory_file()).get_stalled_skills()
    ):
        print(
            f"{skill_ref}: {limit} edits in a row or more showed no gain. Stop "
            "editing it and ask a person whether the skill is the cause."
        )


def record_pairs(skill_ref: str, version: str, summary: str, pairs: Pairs) -> None:
    """Store the comparison as an improvement outcome and print it."""
    gained, lost = len(pairs.gained), len(pairs.lost)
    total = len(pairs.tasks)
    best = f"best of {pairs.drafts} drafts, " if pairs.drafts > 1 else ""
    evidence = f"{best}{gained} gained and {lost} lost of {total} unseen tasks"
    for kind in pairs.worse_kinds:
        accepted = " and was accepted" if kind in pairs.accepted else ""
        evidence += f", {kind} got worse{accepted}"
    ImprovementMemory(_memory_file()).record_improvement_outcome(
        skill_ref,
        ImprovementOutcome(
            version=version,
            change_summary=summary,
            before_score=pairs.before_passes / total,
            after_score=(pairs.before_passes + gained - lost) / total,
            verdict=pairs.verdict,
            evidence=evidence,
            tasks=pairs.tasks,
        ),
    )
    print(f"{skill_ref}: paired comparison {pairs.verdict}: {evidence}")
    for kind, (fixed, broken) in pairs.kinds.items():
        worse = ", worse" if kind in pairs.worse_kinds else ""
        print(f"  {kind}: {fixed} fixed and {broken} broken{worse}")
    if pairs.verdict == "loss":
        for kind, counts in pairs.kinds.items():
            if compare_pairs(*counts) == "gain":
                print(f"  {kind} improved: keep that part in the next draft")
    needed = tasks_needed(gained, lost, total, pairs.drafts)
    if pairs.verdict == "unproven" and needed:
        print(
            f"{skill_ref}: leans to a gain. About {needed} new tasks would give "
            "an even chance of proving it. Tell the user before dropping it."
        )
    if pairs.spent:
        print(
            f"{skill_ref}: {pairs.spent} tasks already judged this skill and "
            "do not count"
        )
    if pairs.lost:
        print(f"{skill_ref}: passed before and fails now: {', '.join(pairs.lost)}")


def skill_ref_for(skill_file: Path) -> str | None:
    """Return ``plugin:skill`` for ``<plugin>/skills/<skill>/SKILL.md``.

    An agent, ``<plugin>/agents/<name>.md``, is ``plugin:agents/name``, so a
    skill of the same name keeps its own record.
    """
    folder = skill_file.resolve().parent
    if skill_file.name == "SKILL.md" and folder.parent.name == "skills":
        plugin_root, name = folder.parent.parent, folder.name
    elif skill_file.suffix == ".md" and folder.name == "agents":
        plugin_root, name = folder.parent, f"agents/{skill_file.stem}"
    else:
        return None
    # A marketplace install nests the plugin under its version directory,
    # so the directory name is the version there. The manifest names it.
    manifest = safe_json_load(plugin_root / ".claude-plugin" / "plugin.json", {})
    plugin = manifest.get("name") if isinstance(manifest, dict) else None
    return f"{plugin or plugin_root.name}:{name}"


def current_metrics(skill_ref: str) -> dict[str, float] | None:
    """Read the gap the monitor would compute now, or None without history.

    ``run_count`` is the history position the evaluation window opens at.
    """
    history = safe_json_load(get_log_directory() / ".history.json", {})
    accuracies = (
        history.get(skill_ref, {}).get("accuracies", [])
        if isinstance(history, dict)
        else []
    )
    if not accuracies:
        return None
    # The window is judged on its last EVAL_TARGET runs, so the baseline
    # covers the same count: the worst of more windows is lower, and a
    # longer baseline would make an unchanged skill look improved.
    baseline_start = max(0, len(accuracies) - ImprovementQueue.EVAL_TARGET)
    return {
        "success_rate": sum(accuracies) / len(accuracies),
        "stability_gap": stability_gap(accuracies),
        "window_baseline_gap": stability_gap_since(accuracies, baseline_start),
        "run_count": len(accuracies),
        "recent_passes": int(sum(accuracies[-RECENT_RUNS:])),
    }


def main(argv: list[str] | None = None) -> int:
    """Bump the version, then start evaluation when a baseline exists."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "skill_file", type=Path, help="path to the SKILL.md or agent file"
    )
    parser.add_argument("--summary", required=True, help="what the change did")
    parser.add_argument(
        "--pairs", type=Path, help="JSON results of the same tasks with both versions"
    )
    parser.add_argument(
        "--drafts",
        type=int,
        default=1,
        help="how many drafts ran on the --pairs tasks, when this is the best",
    )
    parser.add_argument(
        "--allow-worse",
        action="append",
        default=[],
        metavar="RULE",
        help="a rule that got worse, when a person has accepted that",
    )
    args = parser.parse_args(argv)

    skill_ref = skill_ref_for(args.skill_file)
    if skill_ref is None:
        parser.error(
            f"{args.skill_file} is not <plugin>/skills/<skill>/SKILL.md "
            "or <plugin>/agents/<name>.md"
        )

    # Read before the version is bumped, so a bad file changes nothing.
    pairs = None
    if args.pairs is not None:
        try:
            pairs = load_pairs(
                args.pairs,
                _spent_tasks(skill_ref),
                args.drafts,
                frozenset(args.allow_worse),
            )
        except (OSError, ValueError) as e:
            parser.error(f"{args.pairs}: {e}")

    metrics = current_metrics(skill_ref)
    baseline = {
        k: v
        for k, v in (metrics or {}).items()
        if k in ("success_rate", "stability_gap")
    }
    manager = SkillVersionManager(args.skill_file)
    # The best of several drafts stays a draft until its gain is shown.
    if pairs is not None and (
        pairs.verdict == "loss" or (pairs.drafts > 1 and pairs.verdict != "gain")
    ):
        record_pairs(skill_ref, manager.current_version, args.summary, pairs)
        warn_when_stalled(skill_ref)
        print(f"{skill_ref}: not adopted, restore the previous {args.skill_file.name}")
        return 1
    version = manager.bump_version(args.summary, baseline)
    print(f"{skill_ref}: adaptation version {version}")
    if pairs is not None:
        record_pairs(skill_ref, version, args.summary, pairs)
    warn_when_stalled(skill_ref)

    if metrics is None:
        print(f"{skill_ref}: no execution history, so no evaluation window")
        return 0
    queue_file = get_improvement_queue_path()
    queue = ImprovementQueue(queue_file) if queue_file.exists() else None
    if queue is None or skill_ref not in queue.skills:
        print(f"{skill_ref}: not in the improvement queue, so no evaluation window")
        return 0
    queue.start_evaluation(
        skill_ref,
        metrics["window_baseline_gap"],
        history_position=int(metrics["run_count"]),
        version=version,
        change_summary=args.summary,
    )
    print(
        f"{skill_ref}: evaluating against baseline gap "
        f"{metrics['window_baseline_gap']:.2f}"
    )
    passes = int(metrics["recent_passes"])
    runs = min(int(metrics["run_count"]), RECENT_RUNS)
    if not gain_is_possible(passes, runs, queue.EVAL_TARGET):
        print(
            f"{skill_ref}: {passes} of the last {runs} runs passed, so even "
            f"{queue.EVAL_TARGET} passes would not show a gain. This window can "
            "only catch a loss. Use --pairs to show a gain."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
