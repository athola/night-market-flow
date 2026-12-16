# ruff: noqa: D101,D102,D103,PLR2004,E501
"""BDD-style tests for PR preparation helpers.

Tests the PRPrepAnalyzer class from src/sanctum/pr_prep.py.
"""

from __future__ import annotations

from sanctum.pr_prep import (
    BreakingChanges,
    PRPrepAnalyzer,
)


class TestBreakingChanges:
    """Tests for BreakingChanges dataclass."""

    def test_default_initialization(self) -> None:
        """GIVEN breaking flag WHEN BreakingChanges created THEN defaults correct."""
        changes = BreakingChanges(has_breaking_changes=False)
        assert changes.has_breaking_changes is False
        assert changes.breaking_commits == []
        assert changes.affected_apis == []


class TestPRPrepAnalyzer:
    """BDD-style tests for PRPrepAnalyzer."""

    def test_detect_breaking_changes_with_bang_in_commit(self) -> None:
        """
        GIVEN commits with ! marker in message
        WHEN detect_breaking_changes is called
        THEN has_breaking_changes is True
        """
        context = {
            "commits": [
                {"hash": "abc123", "message": "feat!: Change API response format"},
                {"hash": "def456", "message": "feat: Add new endpoint"},
            ],
            "changed_files": [],
        }
        result = PRPrepAnalyzer.detect_breaking_changes(context)
        assert result.has_breaking_changes is True
        assert "abc123" in result.breaking_commits
        assert "def456" not in result.breaking_commits

    def test_detect_breaking_changes_with_breaking_file_type(self) -> None:
        """
        GIVEN files marked as breaking type
        WHEN detect_breaking_changes is called
        THEN affected_apis contains those files
        """
        context = {
            "commits": [],
            "changed_files": [
                {"path": "src/api.py", "type": "breaking"},
            ],
        }
        result = PRPrepAnalyzer.detect_breaking_changes(context)
        assert result.has_breaking_changes is True
        assert "src/api.py" in result.affected_apis

    def test_detect_breaking_changes_with_no_breaking_changes(self) -> None:
        """
        GIVEN context without breaking markers
        WHEN detect_breaking_changes is called
        THEN has_breaking_changes is False
        """
        context = {
            "commits": [{"hash": "abc123", "message": "feat: Add feature"}],
            "changed_files": [{"path": "src/feature.py", "type": "feature"}],
        }
        result = PRPrepAnalyzer.detect_breaking_changes(context)
        assert result.has_breaking_changes is False
