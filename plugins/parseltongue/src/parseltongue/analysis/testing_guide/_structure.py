"""Test structure analysis mixin for TestingGuideSkill."""

from __future__ import annotations

import ast
import re
from typing import Any

from ._constants import MIN_FUNCTIONS_FOR_PARAMETRIZE


class TestStructureMixin:
    """AST-based analysis of test anti-patterns and test recommendations."""

    def _parse_code(self, code: str) -> tuple[ast.Module | None, dict | None]:
        """Parse code into an AST, returning an error dict on failure."""
        try:
            return ast.parse(code), None
        except SyntaxError:
            return None, {"error": "Invalid Python syntax"}

    async def analyze_testing(self, code: str, test_code: str = "") -> dict[str, Any]:
        recommendations: list[dict[str, Any]] = []
        findings: dict[str, Any] = {
            "source_analysis": {},
            "test_analysis": {},
        }

        # Analyze source code
        source_functions, source_classes = self._extract_source_elements(code)
        findings["source_analysis"] = {
            "public_functions": source_functions,
            "classes": source_classes,
        }

        # Analyze test code if provided
        if test_code:
            test_info = self._analyze_test_file(test_code)
            findings["test_analysis"] = test_info
            recommendations.extend(
                self._check_test_recommendations(test_info, source_functions, code)
            )
        elif source_functions:
            recommendations.append(
                {
                    "type": "no_tests",
                    "priority": "high",
                    "message": f"No test code provided. "
                    f"{len(source_functions)} public functions "
                    f"need tests.",
                }
            )

        return {"recommendations": recommendations, "findings": findings}

    def identify_anti_patterns(
        self, code: str, _tree: ast.Module | None = None
    ) -> dict[str, Any]:
        """Identify testing anti-patterns in test code.

        Args:
            code: Test code to analyze
            _tree: Pre-parsed AST (internal optimisation)

        Returns:
            Dictionary containing identified anti-patterns
        """
        anti_patterns: dict[str, Any] = {"recommendations": []}

        if not code:
            return {"anti_patterns": anti_patterns}

        tree = _tree
        if tree is None:
            tree, err = self._parse_code(code)
            if tree is None:
                return {"anti_patterns": anti_patterns, **(err or {})}

        self._check_direct_instantiation(tree, anti_patterns)
        self._check_private_method_testing(code, anti_patterns)
        self._check_assertions(tree, code, anti_patterns)

        return {"anti_patterns": anti_patterns}

    def _check_direct_instantiation(
        self, tree: ast.AST, anti_patterns: dict[str, Any]
    ) -> None:
        """Check for direct class instantiation without fixtures.

        Args:
            tree: AST tree to analyze
            anti_patterns: Dictionary to update with findings
        """
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                for child in ast.walk(node):
                    if (
                        isinstance(child, ast.Call)
                        and isinstance(child.func, ast.Name)
                        and child.func.id[0].isupper()
                    ):
                        anti_patterns["no_fixture_reuse"] = {
                            "creates_new_instance": True,
                            "class_name": child.func.id,
                        }
                        anti_patterns["recommendations"].append(
                            "Use fixtures for shared setup"
                        )

    def _check_private_method_testing(
        self, code: str, anti_patterns: dict[str, Any]
    ) -> None:
        """Check for testing of private methods.

        Args:
            code: Code to analyze
            anti_patterns: Dictionary to update with findings
        """
        if re.search(r"\._\w+\(", code):
            anti_patterns["testing_private_methods"] = True
            anti_patterns["recommendations"].append(
                "Test public API instead of private methods"
            )

    def _check_assertions(
        self, tree: ast.AST, code: str, anti_patterns: dict[str, Any]
    ) -> None:
        """Check for presence of assertions in test functions.

        Args:
            tree: AST tree to analyze
            code: Original code string
            anti_patterns: Dictionary to update with findings
        """
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                has_assert = False
                for child in ast.walk(node):
                    if isinstance(child, ast.Assert):
                        has_assert = True
                    if (
                        isinstance(child, ast.Call)
                        and isinstance(child.func, ast.Attribute)
                        and child.func.attr.startswith("assert")
                    ):
                        has_assert = True
                source_segment = ast.get_source_segment(code, node)
                if not has_assert and (
                    source_segment is None or "assert" not in source_segment
                ):
                    anti_patterns["no_assertions"] = True
                    anti_patterns["recommendations"].append(
                        "Add assertions to verify behavior"
                    )

    def _extract_source_elements(
        self, code: str, _tree: ast.Module | None = None
    ) -> tuple[list[str], list[str]]:
        """Extract public functions and classes from source code.

        Args:
            code: Source code to analyze
            _tree: Pre-parsed AST (internal optimisation)

        Returns:
            Tuple of (functions list, classes list)
        """
        source_functions: list[str] = []
        source_classes: list[str] = []

        tree = _tree
        if tree is None:
            tree, _ = self._parse_code(code)
            if tree is None:
                return source_functions, source_classes

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                source_functions.append(node.name)
            if isinstance(node, ast.ClassDef):
                source_classes.append(node.name)

        return source_functions, source_classes

    def _check_test_recommendations(
        self,
        test_info: dict[str, Any],
        source_functions: list[str],
        code: str,
    ) -> list[dict[str, Any]]:
        """Generate test recommendations based on analysis.

        Args:
            test_info: Test file analysis results
            source_functions: List of public functions in source
            code: Source code to check for I/O operations

        Returns:
            List of recommendation dictionaries
        """
        recommendations: list[dict[str, Any]] = []

        # Find untested functions
        tested_names = set(test_info.get("tested_functions", []))
        for func in source_functions:
            if func not in tested_names and f"test_{func}" not in tested_names:
                has_test = any(func in t for t in tested_names)
                if not has_test:
                    recommendations.append(
                        {
                            "type": "missing_test",
                            "function": func,
                            "priority": "high",
                            "message": f"No test found for '{func}'",
                        }
                    )

        # Check assertion variety
        assertion_types = test_info.get("assertion_types", set())
        if len(assertion_types) <= 1:
            recommendations.append(
                {
                    "type": "assertion_variety",
                    "priority": "medium",
                    "message": "Low assertion variety.",
                }
            )

        # Check fixture usage
        if not test_info.get("uses_fixtures", False):
            recommendations.append(
                {
                    "type": "fixtures",
                    "priority": "medium",
                    "message": "No pytest fixtures detected.",
                }
            )

        # Check parametrize usage
        if (
            not test_info.get("uses_parametrize", False)
            and len(source_functions) > MIN_FUNCTIONS_FOR_PARAMETRIZE
        ):
            recommendations.append(
                {
                    "type": "parametrize",
                    "priority": "low",
                    "message": "Consider @pytest.mark.parametrize.",
                }
            )

        # Check mock usage for external dependencies
        if not test_info.get("uses_mocks", False):
            has_io = any(
                kw in code
                for kw in [
                    "open(",
                    "requests.",
                    "aiohttp",
                    "connect(",
                    "fetch",
                ]
            )
            if has_io:
                recommendations.append(
                    {
                        "type": "mocking",
                        "priority": "medium",
                        "message": "Source has I/O operations "
                        "but tests don't use mocks.",
                    }
                )

        return recommendations

    def _analyze_test_file(
        self, test_code: str, _tree: ast.Module | None = None
    ) -> dict[str, Any]:
        info: dict[str, Any] = {
            "tested_functions": [],
            "assertion_types": set(),
            "uses_fixtures": False,
            "uses_parametrize": False,
            "uses_mocks": False,
            "test_count": 0,
        }

        tree = _tree
        if tree is None:
            tree, _ = self._parse_code(test_code)
            if tree is None:
                return info

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                info["test_count"] += 1
                name = node.name.replace("test_", "", 1)
                info["tested_functions"].append(name)

                # Check for fixture params
                if node.args.args and len(node.args.args) > 1:
                    info["uses_fixtures"] = True

            # Check for decorators
            if isinstance(node, ast.FunctionDef):
                for dec in node.decorator_list:
                    if isinstance(dec, ast.Attribute) and dec.attr == "parametrize":
                        info["uses_parametrize"] = True
                    if isinstance(dec, ast.Name) and dec.id == "fixture":
                        info["uses_fixtures"] = True

        # Check assertions via regex
        for pattern, name in [
            (r"\bassert\b", "assert"),
            (r"assertEqual", "assertEqual"),
            (r"assertRaises", "assertRaises"),
            (r"assertIn", "assertIn"),
            (r"assertTrue", "assertTrue"),
            (r"assertFalse", "assertFalse"),
            (r"assertIsNone", "assertIsNone"),
            (r"pytest\.raises", "pytest.raises"),
        ]:
            if re.search(pattern, test_code):
                info["assertion_types"].add(name)

        # Check for mock usage
        if re.search(r"Mock\(|patch\(|MagicMock\(|AsyncMock\(", test_code):
            info["uses_mocks"] = True

        # Convert set to list for JSON serialization
        info["assertion_types"] = list(info["assertion_types"])

        return info
