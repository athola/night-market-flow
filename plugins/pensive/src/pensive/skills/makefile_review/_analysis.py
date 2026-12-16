"""Analysis mixin: structure, dependencies, variables, target organization."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any


class AnalysisMixin:
    """Analyze makefile structure, dependency chains, variables, and targets."""

    if TYPE_CHECKING:

        def _get_makefile_content(self, context: Any) -> str: ...

        def _extract_targets(self, content: str) -> list[str]: ...

    @staticmethod
    def _find_recipe_end(lines: list[str], start: int) -> int:
        """Find the line index where a recipe block ends."""
        idx = start + 1
        while idx < len(lines) and lines[idx].startswith("\t"):
            idx += 1
        return idx

    @staticmethod
    def _parse_target_deps(content: str) -> dict[str, list[str]]:
        """Parse `target: dep1 dep2` lines into a target-to-deps map."""
        target_deps: dict[str, list[str]] = {}
        target_pattern = re.compile(r"^([a-zA-Z0-9_\-\.]+)\s*:\s*(.*)$", re.MULTILINE)
        for match in target_pattern.finditer(content):
            target_deps[match.group(1)] = match.group(2).split()
        return target_deps

    @staticmethod
    def _find_circular_dependencies(target_deps: dict[str, list[str]]) -> list[str]:
        """Find target pairs that depend on each other directly."""
        circular_dependencies = []
        for target, deps in target_deps.items():
            for dep in deps:
                if dep in target_deps and target in target_deps[dep]:
                    circular_dependencies.append(f"{target} <-> {dep}")
        return circular_dependencies

    def _find_missing_source_dependencies(self, lines: list[str]) -> list[str]:
        """Flag `main`/`parser.o` targets missing their expected source deps."""
        missing_dependencies: list[str] = []
        for i, line in enumerate(lines):
            if re.match(r"^main:", line) and "main.c" not in line:
                missing_dependencies.append(
                    f"Line {i + 1}: main target missing source dependencies"
                )

            if re.match(r"^parser\.o:", line):
                recipe_end = self._find_recipe_end(lines, i)
                target_block = "\n".join(lines[i:recipe_end])
                if "parser.h" not in target_block and "parser.c" in target_block:
                    missing_dependencies.append(
                        f"Line {i + 1}: parser.o missing header dependencies"
                    )
        return missing_dependencies

    @staticmethod
    def _find_header_dependencies(
        target_deps: dict[str, list[str]],
    ) -> tuple[list[str], list[str]]:
        """Flag `.o` targets whose `.c` source has no matching header dep."""
        missing_dependencies: list[str] = []
        header_dependencies: list[str] = []
        for target, deps in target_deps.items():
            if not target.endswith(".o"):
                continue
            base_name = target[:-2]
            has_header = any(dep.endswith((".h", ".hpp")) for dep in deps)
            if f"{base_name}.c" in deps and not has_header:
                missing_dependencies.append(
                    f"{target}: missing header file dependencies"
                )
            if not has_header and target != "%.o":
                header_dependencies.append(f"{target} missing header dependencies")
        return missing_dependencies, header_dependencies

    @staticmethod
    def _find_automatic_dependencies(content: str) -> list[str]:
        """Detect compiler-generated dependency file usage (`-MMD`/`include *.d`)."""
        automatic_dependencies = []
        if re.search(r"-MMD|-MD|-MF", content):
            automatic_dependencies.append("Automatic dependency generation detected")
        if re.search(r"include.*\.d\)", content):
            automatic_dependencies.append("Dependency file inclusion detected")
        return automatic_dependencies

    def analyze_dependencies(self, context: Any) -> dict[str, Any]:
        """Analyze dependency management in makefile."""
        content = self._get_makefile_content(context)
        lines = content.split("\n")

        target_deps = self._parse_target_deps(content)
        circular_dependencies = self._find_circular_dependencies(target_deps)
        missing_dependencies = self._find_missing_source_dependencies(lines)
        header_missing, header_dependencies = self._find_header_dependencies(
            target_deps
        )
        missing_dependencies.extend(header_missing)
        automatic_dependencies = self._find_automatic_dependencies(content)

        return {
            "missing_dependencies": missing_dependencies[:10],
            "circular_dependencies": circular_dependencies,
            "automatic_dependencies": automatic_dependencies,
            "header_dependencies": header_dependencies,
        }

    _VAR_DEF_RE = re.compile(r"^([A-Z_][A-Z0-9_]*)\s*[:?]?=")
    _VAR_USE_RE = re.compile(r"\$\(([A-Z_][A-Z0-9_]*)\)")
    _EMPTY_CRITICAL_RE = re.compile(r"^(CFLAGS|LDFLAGS|SOURCES)\s*=\s*$")
    _TARGET_RE = re.compile(r"^[a-zA-Z0-9_\-]+:\s*(.*)$")
    _BUILTIN_VARS = frozenset({"CC", "CFLAGS", "LDFLAGS", "MAKE", "MAKEFLAGS"})
