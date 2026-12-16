"""Publish egregore discoveries and insights to GitHub Discussions.

Provides a discussion entry model, content type categorization,
rate limiting per work item, and publish tracking for the egregore
autonomous agent orchestrator.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class DiscussionsConfig:
    """Configuration for Discussions publishing."""

    enabled: bool = True
    publish_discoveries: bool = True
    publish_insights: bool = True
    publish_contention: bool = True
    publish_retrospectives: bool = True
    max_per_work_item: int = 10

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a plain dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DiscussionsConfig:
        """Deserialize from a plain dictionary, ignoring unknown keys."""
        known = {
            "enabled",
            "publish_discoveries",
            "publish_insights",
            "publish_contention",
            "publish_retrospectives",
            "max_per_work_item",
        }
        filtered = {k: v for k, v in data.items() if k in known}
        return cls(**filtered)


class DiscussionCategory:
    """Maps egregore content types to GitHub Discussion categories."""

    RESEARCH = "Research"
    WAR_ROOM = "War Room"

    @classmethod
    def for_content_type(cls, content_type: str) -> str:
        """Return the Discussion category for a given content type."""
        mapping = {
            "discovery": cls.RESEARCH,
            "insight": cls.WAR_ROOM,
            "contention": cls.WAR_ROOM,
            "improvement": cls.RESEARCH,
            "tangential_idea": cls.RESEARCH,
            "retrospective": cls.WAR_ROOM,
        }
        return mapping.get(content_type, cls.RESEARCH)


@dataclass
class DiscussionEntry:
    """A discussion entry to be published."""

    title: str
    body: str
    content_type: str  # discovery, insight, contention, etc.
    work_item_id: str = ""
    pipeline_step: str = ""
    tags: list[str] = field(default_factory=list)
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    @property
    def category(self) -> str:
        """Return the GitHub Discussion category for this entry."""
        return DiscussionCategory.for_content_type(self.content_type)


@dataclass
class PublishTracker:
    """Tracks discussions published per work item for rate limiting."""

    counts: dict[str, int] = field(default_factory=dict)

    def can_publish(self, item_id: str, max_per_item: int) -> bool:
        """Return True if the work item has not hit its publish limit."""
        return self.counts.get(item_id, 0) < max_per_item

    def record_publish(self, item_id: str) -> None:
        """Increment the publish count for a work item."""
        self.counts[item_id] = self.counts.get(item_id, 0) + 1

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a plain dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PublishTracker:
        """Deserialize from a plain dictionary."""
        return cls(counts=data.get("counts", {}))
