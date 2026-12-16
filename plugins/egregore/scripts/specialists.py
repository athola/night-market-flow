"""Agent specialization with persistent expertise for egregore pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class SpecialistProfile:
    """Profile for a specialist agent type.

    Each specialist maps to one or more pipeline steps and accumulates
    context and performance metrics across sessions.
    """

    role: str  # "reviewer", "documenter", "tester"
    description: str
    pipeline_steps: list[str]  # Steps this specialist handles
    context_file: str = ""  # Path to persisted context
    items_processed: int = 0
    last_active: str = ""
    performance_metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a plain dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SpecialistProfile:
        """Deserialize from a plain dictionary, ignoring unknown keys."""
        known = {
            "role",
            "description",
            "pipeline_steps",
            "context_file",
            "items_processed",
            "last_active",
            "performance_metrics",
        }
        filtered = {k: v for k, v in data.items() if k in known}
        return cls(**filtered)


# Default specialist definitions
DEFAULT_SPECIALISTS: list[SpecialistProfile] = [
    SpecialistProfile(
        role="reviewer",
        description="Code review specialist with accumulated codebase knowledge",
        pipeline_steps=[
            "code-review",
            "code-refinement",
            "pr-review",
            "fix-pr",
        ],
    ),
    SpecialistProfile(
        role="documenter",
        description="Documentation specialist maintaining consistent style",
        pipeline_steps=["update-docs", "prepare-pr"],
    ),
    SpecialistProfile(
        role="tester",
        description="Testing specialist focused on coverage and quality",
        pipeline_steps=["update-tests"],
    ),
]
