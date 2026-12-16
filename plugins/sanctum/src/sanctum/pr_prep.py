"""Provide PR preparation utilities.

Detect breaking changes in the commits and files a pull request carries.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class BreakingChanges:
    """Breaking change analysis results."""

    has_breaking_changes: bool
    breaking_commits: list[str] = field(default_factory=list)
    affected_apis: list[str] = field(default_factory=list)


class PRPrepAnalyzer:
    """Analyze repository changes for pull request preparation."""

    @staticmethod
    def detect_breaking_changes(context: dict[str, Any]) -> BreakingChanges:
        """Detect breaking changes in commits and files.

        Args:
            context: Dictionary containing 'commits' and 'changed_files'.

        Returns:
            BreakingChanges analysis results.

        """
        # Look for conventional commit breaking change marker (!)
        breaking_commits = [
            commit["hash"]
            for commit in context.get("commits", [])
            if "!" in commit.get("message", "")
        ]

        # Look for files marked as breaking
        affected_apis = [
            file["path"]
            for file in context.get("changed_files", [])
            if file.get("type") == "breaking"
        ]

        return BreakingChanges(
            has_breaking_changes=bool(breaking_commits or affected_apis),
            breaking_commits=breaking_commits,
            affected_apis=affected_apis,
        )
