"""Architecture review skill: mixin-based composition (AR-01).

Public API preserved verbatim from the prior 968-line
``architecture_review.py`` module so existing imports keep
working:

    from pensive.skills.architecture_review import ArchitectureReviewSkill

The skill body now composes five topical mixins
(patterns, principles, documentation, quality, reporting),
each in its own ~100-200 line module mirroring the
``rust_review/`` package layout.
"""

from __future__ import annotations

from typing import Any, ClassVar

from ..base import AnalysisResult, BaseReviewSkill
from ._constants import (
    _BUILTIN_EXC_NAMES,
    _SRP_KEYWORDS,
    COHESION_SCORE_HIGH,
    COHESION_SCORE_MEDIUM,
    COUPLING_DEPENDENCY_SCALE,
    COUPLING_VIOLATION_WEIGHT,
    MIN_ADR_SECTIONS,
    MIN_EVENT_COMPONENTS,
    MIN_LAYERS_FOR_LAYERED,
    MIN_RESPONSIBILITIES_FOR_LOW_COHESION,
    MIN_RESPONSIBILITIES_FOR_MEDIUM_COHESION,
    MIN_SERVICES_FOR_MICROSERVICES,
    MIN_VIOLATIONS_TO_REPORT,
    logger,
)
from .documentation import DocumentationMixin
from .patterns import PatternsMixin
from .principles import PrinciplesMixin
from .quality import QualityMixin
from .reporting import ReportingMixin

_CODE_SUFFIXES = frozenset({".py", ".ts", ".js", ".java", ".rs", ".go"})

# analyze_security_architecture reports these as high; others medium.
_HIGH_VULNERABILITIES = frozenset({"sql_injection", "authorization"})


class _OneFileView:
    """Expose a single file of ``context`` to the repo-level analyzers.

    analyze_scalability_patterns and analyze_security_architecture read
    the first non-empty file they find, so each call sees one file and
    its findings can name it.
    """

    def __init__(self, context: Any, file_path: str) -> None:
        self._context = context
        self._file_path = file_path

    def get_files(self) -> list[str]:
        return [self._file_path]

    def get_file_content(self, _filename: str) -> str:
        return str(self._context.get_file_content(self._file_path))


class ArchitectureReviewSkill(
    PatternsMixin,
    PrinciplesMixin,
    DocumentationMixin,
    QualityMixin,
    ReportingMixin,
    BaseReviewSkill,
):
    """Review software architecture and design patterns."""

    skill_name = "architecture_review"
    supported_languages: ClassVar[list[str]] = [
        "python",
        "typescript",
        "javascript",
        "java",
        "rust",
        "go",
    ]

    def analyze(self, context: Any, file_path: str) -> AnalysisResult:
        """Run the per-file architecture checks over each code file.

        Coupling and drift need inputs the review context lacks
        (``analyze_dependencies``, an intended architecture), and ADR and
        documentation coverage need non-code files, so those analyses
        stay callable on their own and are not part of this pass.
        """
        findings: list[dict[str, Any]] = []
        for target in self._target_files(context, file_path, _CODE_SUFFIXES):
            for item in self.check_separation_of_concerns(context, target):
                findings.append({**item, "severity": "medium"})
            for item in self.check_dependency_inversion(context, target):
                findings.append({**item, "severity": "low"})
            for principle, result in self.analyze_solid_principles(
                context, target
            ).items():
                findings.extend(
                    {
                        "type": principle,
                        "location": target,
                        "severity": "medium",
                        "issue": message,
                    }
                    for message in result["issues"]
                )
            view = _OneFileView(context, target)
            for item in self.analyze_scalability_patterns(view)["bottlenecks"]:
                findings.append({**item, "location": target, "severity": "medium"})
            for item in self.analyze_security_architecture(view)["vulnerabilities"]:
                severity = "high" if item["type"] in _HIGH_VULNERABILITIES else "medium"
                findings.append({**item, "location": target, "severity": severity})
        return AnalysisResult(info={"findings": findings})


__all__ = [
    "COHESION_SCORE_HIGH",
    "COHESION_SCORE_MEDIUM",
    "COUPLING_DEPENDENCY_SCALE",
    "COUPLING_VIOLATION_WEIGHT",
    "MIN_ADR_SECTIONS",
    "MIN_EVENT_COMPONENTS",
    "MIN_LAYERS_FOR_LAYERED",
    "MIN_RESPONSIBILITIES_FOR_LOW_COHESION",
    "MIN_RESPONSIBILITIES_FOR_MEDIUM_COHESION",
    "MIN_SERVICES_FOR_MICROSERVICES",
    "MIN_VIOLATIONS_TO_REPORT",
    "_BUILTIN_EXC_NAMES",
    "_SRP_KEYWORDS",
    "ArchitectureReviewSkill",
]
# AR-F2: ``logger`` is intentionally not exported. The original
# single-file module did not export it either; it stays an
# internal binding accessible via the per-mixin imports.
