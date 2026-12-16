"""Cross-item learning via decision log analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

#: Minimum success rate to label a pattern as SUCCESS vs CAUTION.
SUCCESS_THRESHOLD: float = 0.5


@dataclass
class LearnedPattern:
    """A pattern extracted from decision logs."""

    category: str  # "tech_stack", "failure_mode", "architecture", "approach"
    description: str
    frequency: int = 1
    last_seen: str = ""
    success_count: int = 0
    source_items: list[str] = field(default_factory=list)

    @property
    def success_rate(self) -> float:
        """Compute success rate from integer counts (no drift)."""
        if self.frequency == 0:
            return 0.0
        return self.success_count / self.frequency

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a plain dictionary."""
        return {
            "category": self.category,
            "description": self.description,
            "frequency": self.frequency,
            "last_seen": self.last_seen,
            "success_count": self.success_count,
            "success_rate": self.success_rate,
            "source_items": list(self.source_items),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LearnedPattern:
        """Deserialize from a plain dictionary."""
        known = {
            "category",
            "description",
            "frequency",
            "last_seen",
            "success_count",
            "source_items",
        }
        filtered = {k: v for k, v in data.items() if k in known}
        # Backward compat: reconstruct success_count from success_rate
        if "success_count" not in filtered and "success_rate" in data:
            freq = filtered.get("frequency", 1)
            filtered["success_count"] = round(data["success_rate"] * freq)
        return cls(**filtered)


def _categorize_decision(step: str, choice: str) -> str:
    """Categorize a decision based on step and choice content."""
    choice_lower = choice.lower()
    if any(kw in choice_lower for kw in ["stack", "framework", "library", "tool"]):
        return "tech_stack"
    if any(kw in choice_lower for kw in ["fail", "error", "retry", "skip"]):
        return "failure_mode"
    if any(kw in choice_lower for kw in ["pattern", "architecture", "design"]):
        return "architecture"
    return "approach"


def build_learning_context(patterns: list[LearnedPattern]) -> str:
    """Build a context string from learned patterns for injection.

    Produces a concise summary of relevant patterns that can be
    prepended to the orchestrator's context for the current item.
    """
    if not patterns:
        return ""

    lines = ["## Learned Patterns from Previous Work Items", ""]

    for pattern in patterns:
        if pattern.success_rate >= SUCCESS_THRESHOLD:
            indicator = "SUCCESS"
        else:
            indicator = "CAUTION"
        lines.append(
            f"- [{indicator}] {pattern.description} "
            f"(seen {pattern.frequency}x, {pattern.success_rate:.0%} success)"
        )

    return "\n".join(lines)
