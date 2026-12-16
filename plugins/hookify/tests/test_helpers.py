"""Tests for hookify helper utilities.

Covers all 4 functions in utils/helpers.py: format_rule_name,
get_project_root, validate_event_type, and validate_action_type.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from hookify.utils.helpers import (
    format_rule_name,
    get_project_root,
    validate_action_type,
    validate_event_type,
)


class TestFormatRuleName:
    """Verify format_rule_name converts to kebab-case."""

    @pytest.mark.parametrize(
        ("input_name", "expected"),
        [
            ("Block Dangerous RM", "block-dangerous-rm"),
            ("Warn console.log", "warn-console-log"),
            ("UPPER CASE NAME", "upper-case-name"),
            ("already-kebab", "already-kebab"),
            ("CamelCaseName", "camelcasename"),
            ("has   multiple   spaces", "has-multiple-spaces"),
        ],
    )
    def test_converts_to_kebab_case(self, input_name: str, expected: str) -> None:
        """Various name formats are normalized to kebab-case."""
        assert format_rule_name(input_name) == expected

    @pytest.mark.parametrize(
        ("input_name", "expected"),
        [
            ("  leading-trailing  ", "leading-trailing"),
            ("---hyphen-edges---", "hyphen-edges"),
            ("@special!chars#here", "special-chars-here"),
        ],
    )
    def test_strips_leading_trailing_hyphens(
        self, input_name: str, expected: str
    ) -> None:
        """Leading/trailing non-alphanumeric chars become stripped hyphens."""
        assert format_rule_name(input_name) == expected

    def test_collapses_multiple_hyphens(self) -> None:
        """Adjacent special characters collapse to a single hyphen."""
        assert format_rule_name("a---b") == "a-b"

    def test_empty_string(self) -> None:
        """Empty input returns empty output."""
        assert format_rule_name("") == ""

    def test_single_word(self) -> None:
        """Single lowercase word passes through unchanged."""
        assert format_rule_name("simple") == "simple"

    def test_numeric_content(self) -> None:
        """Numeric characters are preserved."""
        assert format_rule_name("Rule 42 Alpha") == "rule-42-alpha"


class TestGetProjectRoot:
    """Verify get_project_root finds the project root marker."""

    def test_returns_dir_with_git(self, tmp_path: Path) -> None:
        """Directory containing .git is identified as project root."""
        git_dir = tmp_path / ".git"
        git_dir.mkdir()
        with patch("hookify.utils.helpers.Path.cwd", return_value=tmp_path):
            result = get_project_root()
        assert result == tmp_path

    def test_returns_dir_with_claude(self, tmp_path: Path) -> None:
        """Directory containing .claude is identified as project root."""
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()
        with patch("hookify.utils.helpers.Path.cwd", return_value=tmp_path):
            result = get_project_root()
        assert result == tmp_path

    def test_walks_up_to_find_root(self, tmp_path: Path) -> None:
        """Finds .git in a parent directory when cwd is nested."""
        git_dir = tmp_path / ".git"
        git_dir.mkdir()
        nested = tmp_path / "a" / "b" / "c"
        nested.mkdir(parents=True)
        with patch("hookify.utils.helpers.Path.cwd", return_value=nested):
            result = get_project_root()
        assert result == tmp_path

    def test_returns_cwd_when_no_markers(self, tmp_path: Path) -> None:
        """Falls back to cwd when no .git or .claude is found."""
        with patch("hookify.utils.helpers.Path.cwd", return_value=tmp_path):
            result = get_project_root()
        assert result == tmp_path


class TestValidateEventType:
    """Verify validate_event_type accepts only known events."""

    @pytest.mark.parametrize(
        "event",
        ["bash", "file", "stop", "prompt", "all"],
    )
    def test_valid_events(self, event: str) -> None:
        """Each known event type returns True."""
        assert validate_event_type(event) is True

    @pytest.mark.parametrize(
        "event",
        ["Bash", "STOP", "unknown", "", "pre_tool_use"],
    )
    def test_invalid_events(self, event: str) -> None:
        """Unknown or mis-cased event types return False."""
        assert validate_event_type(event) is False


class TestValidateActionType:
    """Verify validate_action_type accepts only known actions."""

    @pytest.mark.parametrize("action", ["warn", "block"])
    def test_valid_actions(self, action: str) -> None:
        """Each known action type returns True."""
        assert validate_action_type(action) is True

    @pytest.mark.parametrize(
        "action",
        ["Warn", "BLOCK", "allow", "deny", ""],
    )
    def test_invalid_actions(self, action: str) -> None:
        """Unknown or mis-cased action types return False."""
        assert validate_action_type(action) is False
