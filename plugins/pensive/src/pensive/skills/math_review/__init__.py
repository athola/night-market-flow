"""Mathematical correctness review skill: mixin-based composition.

Public API preserved verbatim from the prior 703-line
``math_review.py`` module so existing imports keep working:

    from pensive.skills.math_review import MathReviewSkill
"""

from __future__ import annotations

from typing import Any, ClassVar

from ..base import AnalysisResult, BaseReviewSkill
from ._algorithms import AlgorithmsMixin
from ._numerical import NumericalMixin
from ._reporting import ReportingMixin
from ._statistics import StatisticsMixin

# Severity per (analyzer, result key). The key alone is not enough:
# ``edge_case_handling`` lists a defect in the geometry analyzer and a
# safeguard in the proofs analyzer. Pairs absent here are not findings:
# analyze_mathematical_proofs records only safeguards it found, and
# comparison_risks and growth_patterns repeat an entry another key in
# the same result already reports.
_SEVERITY: dict[tuple[str, str], str] = {
    ("analyze_numerical_precision", "precision_issues"): "medium",
    ("analyze_numerical_precision", "stability_problems"): "medium",
    ("analyze_integer_overflow", "overflow_risks"): "high",
    ("analyze_integer_overflow", "unprotected_operations"): "medium",
    ("analyze_matrix_stability", "instability_patterns"): "medium",
    ("analyze_matrix_stability", "condition_number_ignored"): "medium",
    ("analyze_matrix_stability", "unstable_operations"): "medium",
    ("analyze_statistical_fallacies", "p_value_hacking"): "high",
    ("analyze_statistical_fallacies", "multiple_testing_issues"): "medium",
    ("analyze_statistical_fallacies", "correlation_causation_fallacy"): "medium",
    ("analyze_statistical_fallacies", "sampling_biases"): "medium",
    ("analyze_probability_distributions", "statistical_formulas"): "high",
    ("analyze_probability_distributions", "distribution_errors"): "medium",
    ("analyze_probability_distributions", "sampling_issues"): "medium",
    ("analyze_optimization_algorithms", "algorithm_correctness"): "high",
    ("analyze_optimization_algorithms", "convergence_issues"): "medium",
    ("analyze_optimization_algorithms", "stability_problems"): "medium",
    ("analyze_calculus_implementations", "accuracy_problems"): "medium",
    ("analyze_calculus_implementations", "convergence_issues"): "medium",
    ("analyze_calculus_implementations", "numerical_errors"): "medium",
    ("analyze_geometry_trigonometry", "formula_errors"): "high",
    ("analyze_geometry_trigonometry", "edge_case_handling"): "medium",
    ("analyze_geometry_trigonometry", "numerical_stability"): "medium",
    ("analyze_computational_complexity", "complexity_issues"): "low",
    ("analyze_computational_complexity", "inefficient_algorithms"): "low",
    ("analyze_computational_complexity", "optimization_opportunities"): "low",
}

_ANALYZERS = tuple(dict.fromkeys(name for name, _ in _SEVERITY))

_CODE_SUFFIXES = frozenset({".py", ".rs", ".js", ".ts"})


class MathReviewSkill(
    NumericalMixin,
    StatisticsMixin,
    AlgorithmsMixin,
    ReportingMixin,
    BaseReviewSkill,
):
    """Skill for reviewing mathematical correctness in code."""

    skill_name = "math_review"
    supported_languages: ClassVar[list[str]] = [
        "python",
        "rust",
        "javascript",
        "typescript",
    ]

    def analyze(self, context: Any, file_path: str) -> AnalysisResult:
        """Run every math analyzer over the target files."""
        findings: list[dict[str, str]] = []
        for target in self._target_files(context, file_path, _CODE_SUFFIXES):
            for name in _ANALYZERS:
                result = getattr(self, name)(context, target)
                for key, messages in result.items():
                    severity = _SEVERITY.get((name, key))
                    if severity is None:
                        continue
                    findings.extend(
                        {
                            "type": key,
                            "location": target,
                            "severity": severity,
                            "issue": message,
                        }
                        for message in messages
                    )
        return AnalysisResult(info={"findings": findings})


__all__ = ["MathReviewSkill"]
