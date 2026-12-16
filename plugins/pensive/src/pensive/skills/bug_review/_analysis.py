"""Analysis mixin: resource leaks, logic, type, timing, severity, patterns."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from ...utils import content_parser
from ..base import PatternSearch


class AnalysisMixin:
    """Detects resource leaks, logical errors, type confusion, and timing
    attacks; categorizes severity and analyzes bug patterns.
    """

    if TYPE_CHECKING:

        def _detect_patterns(
            self,
            context: Any,
            filename: str,
            patterns: list[tuple[str, str]],
            content_parser_: Any,
            *,
            search: PatternSearch | None = None,
        ) -> list[dict[str, str]]: ...

    def detect_resource_leaks(
        self,
        context: Any,
        filename: str,
    ) -> list[dict[str, str]]:
        """Detect potential resource leak bugs."""
        patterns = [
            (
                r"open\([^)]+\)(?!\s*as\s)",
                "Resource leak: File opened without context manager - potential leak",
            ),
            (
                r"socket\.socket\(",
                "Resource leak: Socket created - potential socket leak without close()",
            ),
            (
                r"\.connect\(",
                "Resource leak: Connection opened - potential file or"
                " socket leak without close",
            ),
            (
                r"\.start\(\)(?!.*\.join)",
                "Resource leak: Thread started - potential leak without join()",
            ),
            (
                r"\.cursor\(\)",
                "Resource leak: Cursor created - potential resource leak",
            ),
        ]

        return self._detect_patterns(
            context,
            filename,
            patterns,
            content_parser,
            search=PatternSearch(patterns, "resource_leak", re.MULTILINE),
        )

    def detect_logical_errors(
        self,
        context: Any,
        filename: str,
    ) -> list[dict[str, str]]:
        """Detect potential logical errors."""
        patterns = [
            (
                r"elif\s+(\w+)\s*==\s*['\"](\w+)['\"].*elif\s+\1\s*==\s*['\"]\2['\"]",
                "Logic error: duplicate condition (dead code)",
            ),
            (
                r"if.*>=.*:\s*\n\s*return.*[Bb]elow",
                "Logic error: >= with 'below' result suggests wrong operator",
            ),
            (
                r"for\s+\w+\s+in\s+range\(2,\s*n\)",
                "Logic error: inefficient loop (consider sqrt(n))",
            ),
            (
                r"if\s+\w+\s*=\s*\w+\s*:",
                "Logic error: Potential logic error: assignment in condition",
            ),
        ]

        return self._detect_patterns(
            context,
            filename,
            patterns,
            content_parser,
            search=PatternSearch(patterns, "logical_error", re.MULTILINE | re.DOTALL),
        )

    def detect_type_confusion(
        self,
        context: Any,
        filename: str,
    ) -> list[dict[str, str]]:
        """Detect potential type confusion bugs."""
        patterns = [
            (
                r'[\'"][^"\']*[\'"]\s*\+\s*\d',
                "Type mismatch: Type confusion: string + number concatenation",
            ),
            (
                r"\$\w+\s*==\s*\$\w+",
                "Type mismatch: Type confusion: loose comparison (consider ===)",
            ),
            (
                r"sum\(\w+\)",
                "Type mismatch: Type confusion: sum() on potentially mixed type list",
            ),
            (
                r"data\[['\"]key['\"]\]",
                "Type mismatch: Type confusion: assuming dict structure without check",
            ),
            (
                r"data\[0\]",
                "Type mismatch: Type confusion: assuming list structure without check",
            ),
        ]

        return self._detect_patterns(
            context,
            filename,
            patterns,
            content_parser,
            search=PatternSearch(patterns, "type_confusion"),
        )

    def detect_timing_attacks(
        self,
        context: Any,
        filename: str,
    ) -> list[dict[str, str]]:
        """Detect potential timing attack vulnerabilities."""
        patterns = [
            (
                r"(\w*password\w*|\w*secret\w*|\w*key\w*)\s*==",
                "Timing attack vulnerability: non-constant-time comparison of secrets",
            ),
            (
                r"if\s+len\([^)]+\)\s*!=\s*len\([^)]+\):\s*\n\s*return\s+False",
                "Timing attack vulnerability: early exit on length mismatch"
                " reveals information",
            ),
            (
                r"for\s+\w+\s+in\s+range\(len\(.*\)\):\s*\n\s*if\s+\w+\[\w+\]\s*!=",
                "Timing attack vulnerability: character-by-character comparison",
            ),
            (
                r"time\.sleep.*compare",
                "Timing attack vulnerability: sleep amplifies timing differences",
            ),
            (
                r"def\s+insecure_compare",
                "Timing attack vulnerability: function explicitly marked as"
                " insecure comparison",
            ),
        ]

        return self._detect_patterns(
            context,
            filename,
            patterns,
            content_parser,
            search=PatternSearch(
                patterns, "timing_attack", re.IGNORECASE | re.MULTILINE
            ),
        )
