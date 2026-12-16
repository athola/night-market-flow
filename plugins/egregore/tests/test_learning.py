"""Tests for cross-item learning via decision log analysis."""

from __future__ import annotations

from learning import (
    LearnedPattern,
    _categorize_decision,
    build_learning_context,
)


class TestCategorizeDecision:
    """Feature: Decision categorization.

    As a learning module
    I want to categorize decisions by their content
    So that patterns are grouped meaningfully
    """

    def test_tech_stack_keywords(self) -> None:
        """Scenario: Decision mentions a framework.

        Given a choice containing 'framework'
        When categorized
        Then the category is 'tech_stack'
        """
        assert _categorize_decision("build", "use Flask framework") == "tech_stack"
        assert _categorize_decision("build", "pick library X") == "tech_stack"
        assert _categorize_decision("build", "choose tool Y") == "tech_stack"

    def test_failure_mode_keywords(self) -> None:
        """Scenario: Decision mentions failure handling.

        Given a choice containing 'retry' or 'error'
        When categorized
        Then the category is 'failure_mode'
        """
        assert _categorize_decision("execute", "retry with backoff") == "failure_mode"
        assert (
            _categorize_decision("execute", "handle error gracefully") == "failure_mode"
        )
        assert _categorize_decision("execute", "skip flaky test") == "failure_mode"

    def test_architecture_keywords(self) -> None:
        """Scenario: Decision mentions architecture.

        Given a choice containing 'pattern' or 'design'
        When categorized
        Then the category is 'architecture'
        """
        assert _categorize_decision("specify", "use observer pattern") == "architecture"
        assert _categorize_decision("specify", "MVC design") == "architecture"

    def test_default_is_approach(self) -> None:
        """Scenario: Decision has no recognized keywords.

        Given a generic choice
        When categorized
        Then the category defaults to 'approach'
        """
        assert _categorize_decision("brainstorm", "just do it") == "approach"


class TestBuildLearningContext:
    """Feature: Context string generation for orchestrator injection.

    As an orchestrator
    I want a formatted summary of learned patterns
    So that I can prepend it to my context for a new work item
    """

    def test_empty_patterns_returns_empty_string(self) -> None:
        """Scenario: No patterns available.

        Given an empty list of patterns
        When building learning context
        Then an empty string is returned
        """
        assert build_learning_context([]) == ""

    def test_context_includes_heading(self) -> None:
        """Scenario: Patterns produce a heading.

        Given at least one pattern
        When building learning context
        Then the output starts with a heading
        """
        patterns = [
            LearnedPattern(
                category="approach",
                description="build: do X",
                frequency=5,
                success_count=4,
            )
        ]
        ctx = build_learning_context(patterns)
        assert ctx.startswith("## Learned Patterns from Previous Work Items")

    def test_success_indicator_for_high_rate(self) -> None:
        """Scenario: High success rate gets SUCCESS indicator.

        Given a pattern with success_rate >= 0.5
        When building learning context
        Then the line includes [SUCCESS]
        """
        patterns = [
            LearnedPattern(
                category="approach",
                description="build: do X",
                frequency=4,
                success_count=3,
            )
        ]
        ctx = build_learning_context(patterns)
        assert "[SUCCESS]" in ctx

    def test_caution_indicator_for_low_rate(self) -> None:
        """Scenario: Low success rate gets CAUTION indicator.

        Given a pattern with success_rate < 0.5
        When building learning context
        Then the line includes [CAUTION]
        """
        patterns = [
            LearnedPattern(
                category="failure_mode",
                description="execute: retry blindly",
                frequency=3,
                success_count=0,
            )
        ]
        ctx = build_learning_context(patterns)
        assert "[CAUTION]" in ctx

    def test_context_includes_frequency_and_rate(self) -> None:
        """Scenario: Context lines show frequency and success rate.

        Given a pattern with frequency=5 and success_rate=0.8
        When building learning context
        Then the output contains 'seen 5x' and '80% success'
        """
        patterns = [
            LearnedPattern(
                category="approach",
                description="build: X",
                frequency=5,
                success_count=4,
            )
        ]
        ctx = build_learning_context(patterns)
        assert "seen 5x" in ctx
        assert "80% success" in ctx


class TestLearnedPatternSerialization:
    """Feature: Pattern persistence via JSON serialization.

    As a learning module
    I want to save and load patterns to/from disk
    So that learning persists across sessions
    """

    def test_to_dict_roundtrip(self) -> None:
        """Scenario: Serialize and deserialize a pattern.

        Given a LearnedPattern with all fields set
        When serialized to dict and back
        Then all fields are preserved
        """
        original = LearnedPattern(
            category="tech_stack",
            description="build: use Flask framework (lightweight)",
            frequency=4,
            last_seen="2026-03-10T00:00:00+00:00",
            success_count=3,
            source_items=["wrk_001", "wrk_002", "wrk_003"],
        )
        d = original.to_dict()
        restored = LearnedPattern.from_dict(d)
        assert restored.category == original.category
        assert restored.description == original.description
        assert restored.frequency == original.frequency
        assert restored.last_seen == original.last_seen
        assert restored.success_count == original.success_count
        assert restored.success_rate == original.success_rate
        assert restored.source_items == original.source_items

    def test_from_dict_backward_compat_with_success_rate(self) -> None:
        """Scenario: Deserialize old format that has success_rate but no success_count.

        Given a dict with success_rate but no success_count
        When deserialized
        Then success_count is reconstructed from success_rate * frequency
        """
        d = {
            "category": "approach",
            "description": "test",
            "frequency": 4,
            "last_seen": "",
            "success_rate": 0.75,
            "source_items": [],
        }
        pattern = LearnedPattern.from_dict(d)
        assert pattern.success_count == 3  # round(0.75 * 4)
        assert pattern.success_rate == 0.75

    def test_from_dict_ignores_unknown_fields(self) -> None:
        """Scenario: Extra fields in dict are ignored.

        Given a dict with an unknown key
        When deserialized
        Then the unknown key is silently dropped
        """
        d = {
            "category": "approach",
            "description": "test",
            "frequency": 2,
            "last_seen": "",
            "success_count": 1,
            "source_items": [],
            "unknown_field": "should be ignored",
        }
        pattern = LearnedPattern.from_dict(d)
        assert pattern.category == "approach"
        assert not hasattr(pattern, "unknown_field")
