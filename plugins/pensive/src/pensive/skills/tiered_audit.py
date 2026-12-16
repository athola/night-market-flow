"""Tiered audit escalation criteria and analysis helpers.

Provides data structures and logic for determining when
to escalate between audit tiers based on git history
analysis results.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class EscalationFlag:
    """A flag indicating an area warrants deeper review."""

    area: str
    reason: str
    detail: str


@dataclass
class Tier1Results:
    """Aggregated results from Tier 1 git-history analysis."""

    churn_flags: list[EscalationFlag] = field(default_factory=list)
    fix_flags: list[EscalationFlag] = field(default_factory=list)
    large_diff_flags: list[EscalationFlag] = field(default_factory=list)
    new_cluster_flags: list[EscalationFlag] = field(default_factory=list)

    def all_flags(self) -> list[EscalationFlag]:
        """Return all flags across all categories."""
        return (
            self.churn_flags
            + self.fix_flags
            + self.large_diff_flags
            + self.new_cluster_flags
        )


def should_escalate_to_tier2(results: Tier1Results) -> bool:
    """Determine whether Tier 1 results warrant Tier 2 escalation.

    Returns True if ANY flag category has flags.
    """
    return len(results.all_flags()) > 0
