"""Design pattern detection skill for parseltongue.

Package layout
--------------
_constants.py      -- shared numeric thresholds and frozen sets
_core.py           -- AST parsing, class/factory/decorator detection,
                      find_patterns, match_patterns
_test_patterns.py  -- recognize_test_patterns
_analysis.py       -- anti-patterns
_improvements.py   -- improvement suggestions
"""

from __future__ import annotations

from ._analysis import AnalysisPatternMixin
from ._constants import (
    _OBSERVER_METHODS,
    MIN_FACTORY_RETURN_CLASSES,
    MIN_OBSERVER_METHODS,
)
from ._core import PatternMatchingCoreMixin
from ._improvements import ImprovementsMixin
from ._test_patterns import TestPatternMixin

__all__ = [
    "MIN_FACTORY_RETURN_CLASSES",
    "MIN_OBSERVER_METHODS",
    "_OBSERVER_METHODS",
    "PatternMatchingSkill",
]


class PatternMatchingSkill(
    PatternMatchingCoreMixin,
    TestPatternMixin,
    AnalysisPatternMixin,
    ImprovementsMixin,
):
    """Detect design patterns in Python code using AST analysis."""
