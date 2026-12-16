"""Tests for egregore agent specialization with persistent expertise."""

from __future__ import annotations

from specialists import (
    DEFAULT_SPECIALISTS,
    SpecialistProfile,
)


class TestSpecialistProfile:
    """Tests for SpecialistProfile dataclass."""

    def test_create_profile_with_required_fields(self) -> None:
        """Given role, description, and steps, creates a valid profile."""
        profile = SpecialistProfile(
            role="reviewer",
            description="Reviews code",
            pipeline_steps=["code-review"],
        )
        assert profile.role == "reviewer"
        assert profile.description == "Reviews code"
        assert profile.pipeline_steps == ["code-review"]

    def test_defaults_for_optional_fields(self) -> None:
        """Given only required fields, optional fields have sensible defaults."""
        profile = SpecialistProfile(
            role="tester",
            description="Runs tests",
            pipeline_steps=["update-tests"],
        )
        assert profile.context_file == ""
        assert profile.items_processed == 0
        assert profile.last_active == ""
        assert profile.performance_metrics == {}

    def test_to_dict_contains_all_fields(self) -> None:
        """Given a profile, to_dict returns all fields as a plain dict."""
        profile = SpecialistProfile(
            role="documenter",
            description="Writes docs",
            pipeline_steps=["update-docs", "prepare-pr"],
            context_file="/tmp/ctx.md",
            items_processed=5,
            last_active="2025-01-01T00:00:00+00:00",
            performance_metrics={"steps": {}},
        )
        d = profile.to_dict()
        assert d["role"] == "documenter"
        assert d["description"] == "Writes docs"
        assert d["pipeline_steps"] == ["update-docs", "prepare-pr"]
        assert d["context_file"] == "/tmp/ctx.md"
        assert d["items_processed"] == 5
        assert d["last_active"] == "2025-01-01T00:00:00+00:00"
        assert d["performance_metrics"] == {"steps": {}}

    def test_to_dict_returns_copies(self) -> None:
        """Given a profile, to_dict returns independent copies of lists/dicts."""
        profile = SpecialistProfile(
            role="reviewer",
            description="Reviews",
            pipeline_steps=["code-review"],
            performance_metrics={"steps": {"code-review": {"attempts": 1}}},
        )
        d = profile.to_dict()
        d["pipeline_steps"].append("extra")
        d["performance_metrics"]["new_key"] = "value"
        assert "extra" not in profile.pipeline_steps
        assert "new_key" not in profile.performance_metrics

    def test_from_dict_roundtrip(self) -> None:
        """Given a serialized dict, from_dict reconstructs the profile."""
        original = SpecialistProfile(
            role="tester",
            description="Testing specialist",
            pipeline_steps=["update-tests"],
            context_file="/some/path.md",
            items_processed=10,
            last_active="2025-06-01T12:00:00+00:00",
            performance_metrics={"steps": {"update-tests": {"attempts": 10}}},
        )
        restored = SpecialistProfile.from_dict(original.to_dict())
        assert restored.role == original.role
        assert restored.description == original.description
        assert restored.pipeline_steps == original.pipeline_steps
        assert restored.context_file == original.context_file
        assert restored.items_processed == original.items_processed
        assert restored.last_active == original.last_active
        assert restored.performance_metrics == original.performance_metrics

    def test_from_dict_ignores_unknown_keys(self) -> None:
        """Given a dict with extra keys, from_dict ignores them."""
        data = {
            "role": "reviewer",
            "description": "Reviews code",
            "pipeline_steps": ["code-review"],
            "unknown_field": "should be ignored",
            "another_unknown": 42,
        }
        profile = SpecialistProfile.from_dict(data)
        assert profile.role == "reviewer"
        assert not hasattr(profile, "unknown_field")


class TestDefaultSpecialists:
    """Tests for the default specialist definitions."""

    def test_three_defaults_exist(self) -> None:
        assert len(DEFAULT_SPECIALISTS) == 3

    def test_default_roles(self) -> None:
        roles = {s.role for s in DEFAULT_SPECIALISTS}
        assert roles == {"reviewer", "documenter", "tester"}

    def test_reviewer_handles_review_steps(self) -> None:
        reviewer = next(s for s in DEFAULT_SPECIALISTS if s.role == "reviewer")
        assert "code-review" in reviewer.pipeline_steps
        assert "code-refinement" in reviewer.pipeline_steps
        assert "pr-review" in reviewer.pipeline_steps
        assert "fix-pr" in reviewer.pipeline_steps

    def test_documenter_handles_doc_steps(self) -> None:
        documenter = next(s for s in DEFAULT_SPECIALISTS if s.role == "documenter")
        assert "update-docs" in documenter.pipeline_steps
        assert "prepare-pr" in documenter.pipeline_steps

    def test_tester_handles_test_steps(self) -> None:
        tester = next(s for s in DEFAULT_SPECIALISTS if s.role == "tester")
        assert "update-tests" in tester.pipeline_steps
