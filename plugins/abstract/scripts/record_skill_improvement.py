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
verdict, because an edit can fit them without helping anywhere else.

Needs PyYAML, so run it under the plugin environment:
``uv run --directory plugins/abstract python scripts/record_skill_improvement.py``.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import NamedTuple

_PLUGIN = Path(__file__).resolve().parent.parent
for _path in (_PLUGIN / "src", _PLUGIN / "hooks"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from abstract.evidence import Verdict, compare_pairs, gain_is_possible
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

    gained: list[str]
    lost: list[str]
    before_passes: int
    total: int

    @property
    def verdict(self) -> Verdict:
        """What the tasks that changed support."""
        return compare_pairs(len(self.gained), len(self.lost))


def load_pairs(path: Path) -> Pairs:
    """Read a paired comparison; ValueError when it is not one."""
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
    unseen = [row for row in rows if not row["seen"]]
    if not unseen:
        raise ValueError("no unseen task: every task was seen while writing the edit")
    return Pairs(
        gained=[r["task"] for r in unseen if r["after"] and not r["before"]],
        lost=[r["task"] for r in unseen if r["before"] and not r["after"]],
        before_passes=sum(r["before"] for r in unseen),
        total=len(unseen),
    )


def record_pairs(skill_ref: str, version: str, summary: str, pairs: Pairs) -> None:
    """Store the comparison as an improvement outcome and print it."""
    gained, lost = len(pairs.gained), len(pairs.lost)
    evidence = f"{gained} gained and {lost} lost of {pairs.total} unseen tasks"
    ImprovementMemory(
        get_claude_home() / "skills" / "improvement_memory.json"
    ).record_improvement_outcome(
        skill_ref,
        ImprovementOutcome(
            version=version,
            change_summary=summary,
            before_score=pairs.before_passes / pairs.total,
            after_score=(pairs.before_passes + gained - lost) / pairs.total,
            verdict=pairs.verdict,
            evidence=evidence,
        ),
    )
    print(f"{skill_ref}: paired comparison {pairs.verdict}: {evidence}")
    if pairs.lost:
        print(f"{skill_ref}: passed before and fails now: {', '.join(pairs.lost)}")


def skill_ref_for(skill_file: Path) -> str | None:
    """Return ``plugin:skill`` for ``<plugin>/skills/<skill>/SKILL.md``."""
    skill_dir = skill_file.resolve().parent
    if skill_file.name != "SKILL.md" or skill_dir.parent.name != "skills":
        return None
    plugin_root = skill_dir.parent.parent
    # A marketplace install nests the plugin under its version directory,
    # so the directory name is the version there. The manifest names it.
    manifest = safe_json_load(plugin_root / ".claude-plugin" / "plugin.json", {})
    plugin = manifest.get("name") if isinstance(manifest, dict) else None
    return f"{plugin or plugin_root.name}:{skill_dir.name}"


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
    parser.add_argument("skill_file", type=Path, help="path to the SKILL.md")
    parser.add_argument("--summary", required=True, help="what the change did")
    parser.add_argument(
        "--pairs", type=Path, help="JSON results of the same tasks with both versions"
    )
    args = parser.parse_args(argv)

    skill_ref = skill_ref_for(args.skill_file)
    if skill_ref is None:
        parser.error(f"{args.skill_file} is not <plugin>/skills/<skill>/SKILL.md")

    # Read before the version is bumped, so a bad file changes nothing.
    pairs = None
    if args.pairs is not None:
        try:
            pairs = load_pairs(args.pairs)
        except (OSError, ValueError) as e:
            parser.error(f"{args.pairs}: {e}")

    metrics = current_metrics(skill_ref)
    baseline = {
        k: v
        for k, v in (metrics or {}).items()
        if k in ("success_rate", "stability_gap")
    }
    version = SkillVersionManager(args.skill_file).bump_version(args.summary, baseline)
    print(f"{skill_ref}: adaptation version {version}")
    if pairs is not None:
        record_pairs(skill_ref, version, args.summary, pairs)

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
