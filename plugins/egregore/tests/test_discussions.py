"""Tests for the egregore GitHub Discussions publishing module."""

from __future__ import annotations

import pytest
from discussions import (
    DiscussionCategory,
    DiscussionEntry,
    DiscussionsConfig,
    PublishTracker,
)


class TestDiscussionsConfig:
    """Feature: Discussions configuration management.

    As an egregore operator
    I want to configure which discussion types are published
    So that I control what appears in GitHub Discussions
    """

    def test_defaults_enable_all_types(self) -> None:
        """Scenario: Default config enables all publishing.

        Given a fresh DiscussionsConfig
        When I check the defaults
        Then all content types are enabled
        """
        cfg = DiscussionsConfig()
        assert cfg.enabled is True
        assert cfg.publish_discoveries is True
        assert cfg.publish_insights is True
        assert cfg.publish_contention is True
        assert cfg.publish_retrospectives is True
        assert cfg.max_per_work_item == 10

    def test_to_dict_returns_all_fields(self) -> None:
        """Scenario: Serialization includes every field.

        Given a DiscussionsConfig with custom values
        When I call to_dict
        Then the dict contains all fields with correct values
        """
        cfg = DiscussionsConfig(
            enabled=False,
            publish_discoveries=False,
            publish_insights=True,
            publish_contention=False,
            publish_retrospectives=True,
            max_per_work_item=5,
        )
        data = cfg.to_dict()
        assert data["enabled"] is False
        assert data["publish_discoveries"] is False
        assert data["publish_insights"] is True
        assert data["publish_contention"] is False
        assert data["publish_retrospectives"] is True
        assert data["max_per_work_item"] == 5

    def test_from_dict_restores_values(self) -> None:
        """Scenario: Deserialization restores original values.

        Given a dict with config values
        When I call from_dict
        Then the resulting config matches the dict
        """
        data = {
            "enabled": False,
            "publish_discoveries": True,
            "publish_insights": False,
            "publish_contention": True,
            "publish_retrospectives": False,
            "max_per_work_item": 3,
        }
        cfg = DiscussionsConfig.from_dict(data)
        assert cfg.enabled is False
        assert cfg.publish_insights is False
        assert cfg.max_per_work_item == 3

    def test_from_dict_ignores_unknown_keys(self) -> None:
        """Scenario: Unknown keys in dict are silently ignored.

        Given a dict with extra unknown keys
        When I call from_dict
        Then no error is raised and known keys are loaded
        """
        data = {
            "enabled": True,
            "unknown_field": "should be ignored",
            "another_unknown": 42,
        }
        cfg = DiscussionsConfig.from_dict(data)
        assert cfg.enabled is True
        assert not hasattr(cfg, "unknown_field")

    def test_roundtrip_through_dict(self) -> None:
        """Scenario: to_dict then from_dict preserves all values.

        Given a DiscussionsConfig with non-default values
        When I serialize and deserialize
        Then the result matches the original
        """
        original = DiscussionsConfig(
            enabled=False,
            publish_discoveries=False,
            publish_insights=True,
            publish_contention=False,
            publish_retrospectives=True,
            max_per_work_item=7,
        )
        restored = DiscussionsConfig.from_dict(original.to_dict())
        assert restored.enabled == original.enabled
        assert restored.publish_discoveries == original.publish_discoveries
        assert restored.publish_insights == original.publish_insights
        assert restored.publish_contention == original.publish_contention
        assert restored.publish_retrospectives == original.publish_retrospectives
        assert restored.max_per_work_item == original.max_per_work_item


class TestDiscussionCategory:
    """Feature: Content type to Discussion category mapping.

    As an egregore operator
    I want discoveries routed to Research and insights to War Room
    So that discussions land in the right GitHub category
    """

    @pytest.mark.parametrize(
        ("content_type", "expected"),
        [
            ("discovery", "Research"),
            ("improvement", "Research"),
            ("tangential_idea", "Research"),
            ("insight", "War Room"),
            ("contention", "War Room"),
            ("retrospective", "War Room"),
        ],
        ids=[
            "discovery-to-research",
            "improvement-to-research",
            "tangential-idea-to-research",
            "insight-to-war-room",
            "contention-to-war-room",
            "retrospective-to-war-room",
        ],
    )
    def test_known_types_map_to_correct_category(
        self, content_type: str, expected: str
    ) -> None:
        """Scenario: Known content types map to expected categories.

        Given a known content type
        When I look up its category
        Then it returns the correct GitHub Discussion category
        """
        assert DiscussionCategory.for_content_type(content_type) == expected

    def test_unknown_type_defaults_to_research(self) -> None:
        """Scenario: Unknown content types fall back to Research.

        Given an unrecognized content type
        When I look up its category
        Then it returns Research as default
        """
        assert DiscussionCategory.for_content_type("unknown_type") == "Research"


class TestDiscussionEntry:
    """Feature: Discussion entry data model.

    As an egregore pipeline step
    I want to create discussion entries with metadata
    So that discoveries carry full context when published
    """

    def test_category_property_delegates_to_category_class(self) -> None:
        """Scenario: Entry category comes from DiscussionCategory mapping.

        Given a DiscussionEntry with content_type 'insight'
        When I access its category property
        Then it returns 'War Room'
        """
        entry = DiscussionEntry(
            title="Test insight",
            body="Some insight body",
            content_type="insight",
        )
        assert entry.category == "War Room"

    def test_default_tags_are_empty(self) -> None:
        """Scenario: Tags default to empty list.

        Given a DiscussionEntry created without tags
        When I check tags
        Then it is an empty list
        """
        entry = DiscussionEntry(
            title="Test",
            body="Body",
            content_type="discovery",
        )
        assert entry.tags == []

    def test_created_at_has_default(self) -> None:
        """Scenario: Timestamp is auto-populated.

        Given a DiscussionEntry created without explicit timestamp
        When I check created_at
        Then it is a non-empty ISO format string
        """
        entry = DiscussionEntry(
            title="Test",
            body="Body",
            content_type="discovery",
        )
        assert len(entry.created_at) > 0
        assert "T" in entry.created_at  # ISO format contains 'T'


class TestPublishTracker:
    """Feature: Per-work-item rate limiting.

    As an egregore operator
    I want to limit how many discussions a single work item produces
    So that noisy items do not flood GitHub Discussions
    """

    def test_fresh_tracker_allows_publishing(self) -> None:
        """Scenario: New tracker allows publishing for any item.

        Given an empty PublishTracker
        When I check if WI-1 can publish with max 5
        Then it returns True
        """
        tracker = PublishTracker()
        assert tracker.can_publish("WI-1", 5) is True

    def test_record_increments_count(self) -> None:
        """Scenario: Recording a publish increments the count.

        Given a tracker with no publishes for WI-1
        When I record a publish for WI-1
        Then the count for WI-1 is 1
        """
        tracker = PublishTracker()
        tracker.record_publish("WI-1")
        assert tracker.counts["WI-1"] == 1

    def test_blocks_at_max(self) -> None:
        """Scenario: Tracker blocks publishing when limit is reached.

        Given a tracker with 3 publishes for WI-1
        When I check if WI-1 can publish with max 3
        Then it returns False
        """
        tracker = PublishTracker(counts={"WI-1": 3})
        assert tracker.can_publish("WI-1", 3) is False

    def test_allows_just_under_max(self) -> None:
        """Scenario: Tracker allows publishing when count is below max.

        Given a tracker with 2 publishes for WI-1
        When I check if WI-1 can publish with max 3
        Then it returns True
        """
        tracker = PublishTracker(counts={"WI-1": 2})
        assert tracker.can_publish("WI-1", 3) is True

    def test_different_items_tracked_independently(self) -> None:
        """Scenario: Each work item has its own counter.

        Given WI-1 is at limit but WI-2 has zero publishes
        When I check if WI-2 can publish
        Then it returns True
        """
        tracker = PublishTracker(counts={"WI-1": 10})
        assert tracker.can_publish("WI-2", 10) is True

    def test_to_dict_serializes_counts(self) -> None:
        """Scenario: Serialization preserves counts.

        Given a tracker with multiple items
        When I call to_dict
        Then the dict has a counts key matching the data
        """
        tracker = PublishTracker(counts={"WI-1": 3, "WI-2": 7})
        data = tracker.to_dict()
        assert data == {"counts": {"WI-1": 3, "WI-2": 7}}

    def test_from_dict_restores_counts(self) -> None:
        """Scenario: Deserialization restores counts.

        Given a dict with counts
        When I call from_dict
        Then the tracker has the correct counts
        """
        tracker = PublishTracker.from_dict({"counts": {"WI-5": 2}})
        assert tracker.counts == {"WI-5": 2}

    def test_from_dict_handles_missing_counts(self) -> None:
        """Scenario: Empty dict produces empty tracker.

        Given an empty dict
        When I call from_dict
        Then the tracker has zero counts
        """
        tracker = PublishTracker.from_dict({})
        assert tracker.counts == {}
