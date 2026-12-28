"""Persistent improvement memory for the Hyperagents self-improvement loop.

Implements the persistent memory pattern from Zhang et al. (2026):
stores synthesized insights, causal hypotheses, and forward-looking
strategies that persist across runs, so improvement compounds each
time LEARNINGS.md is regenerated.

Storage: ~/.claude/skills/improvement_memory.json
Consumed by: skill-improver for data-driven improvement decisions.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ._vendored_leyline_atomic_file import write_atomic
from .evidence import Verdict
from .stdlib_helpers import emit_warn, safe_json_load


@dataclass
class ImprovementOutcome:
    """Data for a single improvement attempt.

    ``verdict`` says what the runs behind the scores support, and
    ``evidence`` gives their counts. Scores alone prove nothing: 60% to
    80% is a gain over hundreds of runs and noise over ten. ``tasks`` names
    the tasks a paired comparison was judged on.
    """

    version: str
    change_summary: str
    before_score: float
    after_score: float
    hypothesis: str | None = None
    verdict: Verdict = "unproven"
    evidence: str = ""
    tasks: tuple[str, ...] = ()


_OUTCOME_TYPES: dict[Verdict, str] = {
    "gain": "success",
    "loss": "failure",
    "unproven": "neutral",
}


def _warn(message: str) -> None:
    """Forward to the shared stderr writer (D-12)."""
    emit_warn("improvement_memory", message)


class ImprovementMemory:
    """Persistent memory for improvement insights.

    Implements the Hyperagents paper's (Zhang et al., 2026) persistent
    memory pattern. Stores synthesized insights beyond raw metrics:
    causal hypotheses about what improvements worked and why,
    best-performer analysis, and forward-looking strategies.

    Survives LEARNINGS.md regeneration. Consumed by skill-improver
    for data-driven improvement decisions.

    Storage: ~/.claude/skills/improvement_memory.json
    """

    CATEGORIES = (
        "strategy_success",
        "strategy_failure",
        "causal_hypothesis",
        "best_performer_analysis",
        "regression_diagnosis",
    )

    MAX_INSIGHTS_PER_SKILL = 50
    MAX_OUTCOMES_PER_SKILL = 100
    MAX_EDITS_WITHOUT_GAIN = 3

    def __init__(self, memory_file: Path) -> None:
        self.memory_file = memory_file
        self.insights: dict[str, list[dict[str, Any]]] = {}
        self.outcomes: dict[str, list[dict[str, Any]]] = {}
        self._load()

    def _load(self) -> None:
        """Load memory from disk, creating if absent."""
        if self.memory_file.exists():
            data = safe_json_load(self.memory_file)
            if data is None:
                _warn(f"corrupt memory file {self.memory_file}")
                backup = self.memory_file.with_suffix(".corrupt")
                try:
                    self.memory_file.rename(backup)
                    _warn(f"backed up corrupt file to {backup}")
                except OSError:
                    pass
                self.insights = {}
                self.outcomes = {}
            else:
                self.insights = data.get("insights", {})
                self.outcomes = data.get("outcomes", {})
        else:
            self._save()

    def _save(self) -> None:
        """Persist memory to disk using atomic write."""
        self.memory_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            write_atomic(
                self.memory_file,
                json.dumps(
                    {"insights": self.insights, "outcomes": self.outcomes}, indent=2
                ),
                mode=None,
            )
        except OSError as e:
            _warn(f"failed to save memory to {self.memory_file}: {e}")

    def _prune_insights(self, skill_ref: str) -> None:
        """Keep only the most recent MAX_INSIGHTS_PER_SKILL entries."""
        entries = self.insights.get(skill_ref, [])
        if len(entries) > self.MAX_INSIGHTS_PER_SKILL:
            self.insights[skill_ref] = entries[-self.MAX_INSIGHTS_PER_SKILL :]

    def _prune_outcomes(self, skill_ref: str) -> None:
        """Keep only the most recent MAX_OUTCOMES_PER_SKILL entries."""
        entries = self.outcomes.get(skill_ref, [])
        if len(entries) > self.MAX_OUTCOMES_PER_SKILL:
            self.outcomes[skill_ref] = entries[-self.MAX_OUTCOMES_PER_SKILL :]

    def record_insight(
        self,
        skill_ref: str,
        category: str,
        insight: str,
        evidence: list | None = None,
    ) -> bool:
        """Record a synthesized insight about a skill.

        Categories: strategy_success, strategy_failure,
        causal_hypothesis, best_performer_analysis, regression_diagnosis.

        Returns True if recorded, False if invalid category.
        """
        if category not in self.CATEGORIES:
            _warn(f"unknown insight category {category!r} for skill {skill_ref!r}")
            return False

        entry: dict[str, Any] = {
            "category": category,
            "insight": insight,
            "evidence": evidence or [],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        skill_insights = self.insights.setdefault(skill_ref, [])
        skill_insights.append(entry)
        self._prune_insights(skill_ref)
        self._save()
        return True

    def record_improvement_outcome(
        self,
        skill_ref: str,
        outcome: ImprovementOutcome,
    ) -> None:
        """Record the outcome of an improvement attempt.

        Stores before/after scores, the change summary, and the causal
        hypothesis for why it worked or failed. The verdict sets the
        type: success for a gain, failure for a loss, neutral when the
        runs support neither.
        """
        entry: dict[str, Any] = {
            "version": outcome.version,
            "change_summary": outcome.change_summary,
            "before_score": outcome.before_score,
            "after_score": outcome.after_score,
            "improvement": outcome.after_score - outcome.before_score,
            "hypothesis": outcome.hypothesis,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "outcome_type": _OUTCOME_TYPES[outcome.verdict],
            "verdict": outcome.verdict,
            "evidence": outcome.evidence,
            "tasks": list(outcome.tasks),
        }

        skill_outcomes = self.outcomes.setdefault(skill_ref, [])
        skill_outcomes.append(entry)
        self._prune_outcomes(skill_ref)
        self._save()

    def get_effective_strategies(
        self,
        skill_ref: str | None = None,
        min_improvement: float = 0.1,
    ) -> list:
        """Get improvement strategies that demonstrably worked.

        Returns outcomes whose runs support a gain of min_improvement or
        more, sorted by improvement magnitude descending. An outcome stored
        without a verdict was classified by comparing two rates, so it is
        left out.
        """
        candidates = self._collect_outcomes(skill_ref)
        # Tolerance: 0.3 - 0.2 is 0.09999999999999998, which must count as 0.1.
        effective = [
            o
            for o in candidates
            if o.get("verdict") == "gain" and o["improvement"] >= min_improvement - 1e-9
        ]
        effective.sort(key=lambda o: o["improvement"], reverse=True)
        return effective

    def get_failed_strategies(
        self,
        skill_ref: str | None = None,
    ) -> list:
        """Get improvement strategies that caused regression.

        Returns outcomes whose runs support a loss.
        """
        candidates = self._collect_outcomes(skill_ref)
        return [o for o in candidates if o.get("verdict") == "loss"]

    def spent_tasks(self, skill_ref: str) -> set[str]:
        """Return the tasks that have already judged an edit of this skill.

        A task that helped choose one edit favors it the next time, so it
        counts once (ADR-0042).
        """
        return {
            task
            for outcome in self.outcomes.get(skill_ref, [])
            for task in outcome.get("tasks", [])
        }

    def get_stalled_skills(self) -> list[str]:
        """Return skills whose latest edits, three or more, showed no gain."""
        return [
            ref
            for ref, outcomes in self.outcomes.items()
            if self._edits_since_gain(outcomes) >= self.MAX_EDITS_WITHOUT_GAIN
        ]

    def get_causal_hypotheses(self, skill_ref: str) -> list:
        """Get all causal hypotheses for a skill.

        Returns insights with category 'causal_hypothesis', sorted by
        timestamp (most recent first).
        """
        entries = self.insights.get(skill_ref, [])
        hypotheses = [e for e in entries if e["category"] == "causal_hypothesis"]
        hypotheses.sort(key=lambda e: e["timestamp"], reverse=True)
        return hypotheses

    # Internal helpers

    @staticmethod
    def _edits_since_gain(outcomes: list[dict[str, Any]]) -> int:
        """Count edits after the last gain.

        One edit can store two outcomes, a paired comparison and a closed
        window, so edits are counted and outcomes are not.
        """
        edits = set()
        for outcome in reversed(outcomes):
            if "verdict" not in outcome:
                continue  # stored before ADR-0041, so it was never judged
            edit = (outcome["version"], outcome["change_summary"])
            if outcome["verdict"] == "gain":
                edits.discard(edit)
                break
            edits.add(edit)
        return len(edits)

    def _collect_outcomes(self, skill_ref: str | None) -> list[dict[str, Any]]:
        """Collect outcomes for one skill or all skills."""
        if skill_ref is not None:
            return list(self.outcomes.get(skill_ref, []))
        result: list[dict[str, Any]] = []
        for skill_outcomes in self.outcomes.values():
            result.extend(skill_outcomes)
        return result
