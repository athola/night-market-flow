"""API review skill: mixin-based composition.

Public API preserved verbatim from the prior 760-line
``api_review.py`` module so existing imports keep working:

    from pensive.skills.api_review import ApiReviewSkill
"""

from __future__ import annotations

from typing import Any, ClassVar

from ..base import AnalysisResult, BaseReviewSkill
from ._language import LanguageMixin
from ._quality import QualityMixin
from ._reporting import ReportingMixin

__all__ = ["ApiReviewSkill"]

# Surface analyzer per suffix. Each counts exports; none reports issues.
_SURFACE_BY_SUFFIX = {
    ".ts": "analyze_typescript_api",
    ".tsx": "analyze_typescript_api",
    ".js": "analyze_javascript_api",
    ".jsx": "analyze_javascript_api",
    ".py": "analyze_python_api",
    ".rs": "analyze_rust_api",
}

# Checks that return finding dicts carrying their own severity.
_ISSUE_CHECKS = (
    "check_documentation",
    "check_naming_consistency",
    "check_error_handling",
    "check_breaking_changes",
    "validate_rest_patterns",
    "check_input_validation",
    "check_security_practices",
    "analyze_performance_implications",
)


class ApiReviewSkill(
    LanguageMixin,
    QualityMixin,
    ReportingMixin,
    BaseReviewSkill,
):
    """Review API surface and quality."""

    skill_name: ClassVar[str] = "api_review"
    supported_languages: ClassVar[list[str]] = [
        "typescript",
        "javascript",
        "python",
        "rust",
    ]

    def analyze(self, context: Any, file_path: str) -> AnalysisResult:
        """Run the API checks over each supported file."""
        findings: list[dict[str, Any]] = []
        surface: dict[str, dict[str, Any]] = {}
        targets = self._target_files(context, file_path, frozenset(_SURFACE_BY_SUFFIX))
        for target in targets:
            suffix = target[target.rfind(".") :]
            surface[target] = getattr(self, _SURFACE_BY_SUFFIX[suffix])(context, target)
            for check in _ISSUE_CHECKS:
                findings.extend(getattr(self, check)(context, target))
            findings.extend(
                {
                    "type": "versioning",
                    "location": target,
                    "severity": "medium",
                    "issue": message,
                }
                for message in self.analyze_versioning(context, target)[
                    "inconsistencies"
                ]
            )
        return AnalysisResult(info={"findings": findings, "api_surface": surface})
