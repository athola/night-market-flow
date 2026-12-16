"""Quality mixin: performance, portability, security, modernization."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from ._constants import (
    MIN_CP_OPERATIONS_FOR_WARNING,
    MIN_TARGETS_FOR_PARALLEL,
)


class QualityMixin:
    """Analyze makefile performance, portability, security, and modernization."""

    if TYPE_CHECKING:

        def _get_makefile_content(self, context: Any) -> str: ...

        def _extract_targets(self, content: str) -> list[str]: ...

    def analyze_performance(self, context: Any) -> dict[str, Any]:
        """Analyze makefile for performance bottlenecks."""
        content = self._get_makefile_content(context)

        parallelization_issues = []
        targets = self._extract_targets(content)
        build_targets = [t for t in targets if re.match(r"build\d+|source\d+\.o", t)]
        if len(build_targets) >= MIN_TARGETS_FOR_PARALLEL:
            parallelization_issues.append(
                f"{len(build_targets)} sequential build targets detected"
            )

        if (
            not re.search(r"(-j|MAKEFLAGS.*-j|parallel)", content)
            and len(targets) > MIN_TARGETS_FOR_PARALLEL
        ):
            parallelization_issues.append("No parallel execution configuration found")

        if re.search(r"^source\d+\.o:.*\n\tgcc -c", content, re.MULTILINE):
            parallelization_issues.append("Sequential object file compilation detected")

        unnecessary_rebuilds = []
        if re.search(r"date >|timestamp", content):
            unnecessary_rebuilds.append(
                "Timestamp generation may cause unnecessary rebuilds"
            )

        inefficient_operations = []
        lines = content.split("\n")
        cp_count = 0
        for line in lines:
            if line.startswith("\t") and re.search(r"cp -r", line):
                cp_count += 1
        if cp_count >= MIN_CP_OPERATIONS_FOR_WARNING:
            inefficient_operations.append("Multiple sequential cp commands detected")

        file_operations = []
        for i, line in enumerate(lines):
            if re.search(r"(cp -r|tar czf|rsync)", line):
                file_operations.append(
                    f"Line {i + 1}: File operation - {line.strip()[:50]}"
                )

        return {
            "parallelization_issues": parallelization_issues,
            "unnecessary_rebuilds": unnecessary_rebuilds,
            "inefficient_operations": inefficient_operations,
            "file_operations": file_operations[:5],
        }
