"""analyze() contract for the api, math and architecture review skills.

CodeReviewWorkflow reads ``result.info["findings"]`` and counts each
finding by its ``severity``. These tests hold the three skills to that
contract, so their analyzers reach the review output.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from pensive.skills.api_review import ApiReviewSkill
from pensive.skills.architecture_review import ArchitectureReviewSkill
from pensive.skills.math_review import MathReviewSkill
from pensive.workflows.code_review import CodeReviewWorkflow

if TYPE_CHECKING:
    from pathlib import Path

SEVERITIES = {"critical", "high", "medium", "low"}


class FakeContext:
    """Minimal context matching the workflow's _ReviewContext API."""

    def __init__(self, files: dict[str, str]) -> None:
        self._files = files

    def get_files(self) -> list[str]:
        return list(self._files)

    def get_file_content(self, filename: str) -> str:
        return self._files.get(filename, "")


def _assert_contract(findings: list[dict], files: set[str]) -> None:
    assert findings, "expected at least one finding"
    for f in findings:
        assert f["severity"] in SEVERITIES
        assert f["location"] in files
        assert f["issue"]
        assert f["type"]


FLOAT_EQ = "def same(a, b):\n    return a == b\n"
UNDOCUMENTED_TS = "export function fetchUser(id) {\n  return db.get(id);\n}\n"
INSECURE_PY = (
    "class UserService:\n"
    "    def delete_user(self, user_id):\n"
    "        cursor.execute(f'DELETE FROM users WHERE id = {user_id}')\n"
)


@pytest.mark.unit
class TestMathAnalyze:
    def test_reports_float_equality_as_finding(self) -> None:
        ctx = FakeContext({"calc.py": FLOAT_EQ})
        result = MathReviewSkill().analyze(ctx, "")
        findings = result.info["findings"]
        _assert_contract(findings, {"calc.py"})
        assert any("equality" in f["issue"].lower() for f in findings)

    def test_positive_observations_are_not_findings(self) -> None:
        code = "def is_prime(n):\n    if n < 2:\n        return False\n"
        result = MathReviewSkill().analyze(FakeContext({"p.py": code}), "")
        assert result.info["findings"] == []

    def test_file_path_limits_scan(self) -> None:
        ctx = FakeContext({"calc.py": FLOAT_EQ, "other.py": FLOAT_EQ})
        findings = MathReviewSkill().analyze(ctx, "other.py").info["findings"]
        assert {f["location"] for f in findings} == {"other.py"}

    def test_empty_context_yields_no_findings(self) -> None:
        assert MathReviewSkill().analyze(FakeContext({}), "").info["findings"] == []


@pytest.mark.unit
class TestApiAnalyze:
    def test_reports_undocumented_export(self) -> None:
        ctx = FakeContext({"api/users.ts": UNDOCUMENTED_TS})
        findings = ApiReviewSkill().analyze(ctx, "").info["findings"]
        _assert_contract(findings, {"api/users.ts"})
        assert any(f["type"] == "missing_documentation" for f in findings)

    def test_skips_unsupported_files(self) -> None:
        ctx = FakeContext({"notes.md": UNDOCUMENTED_TS})
        assert ApiReviewSkill().analyze(ctx, "").info["findings"] == []


@pytest.mark.unit
class TestArchitectureAnalyze:
    def test_reports_sql_injection_in_its_file(self) -> None:
        ctx = FakeContext({"ok.py": "x = 1\n", "svc.py": INSECURE_PY})
        findings = ArchitectureReviewSkill().analyze(ctx, "").info["findings"]
        _assert_contract(findings, {"ok.py", "svc.py"})
        injection = [f for f in findings if f["type"] == "sql_injection"]
        assert [f["location"] for f in injection] == ["svc.py"]

    def test_clean_file_yields_no_findings(self) -> None:
        ctx = FakeContext({"ok.py": "x = 1\n"})
        assert ArchitectureReviewSkill().analyze(ctx, "").info["findings"] == []


@pytest.mark.unit
def test_workflow_surfaces_math_and_api_findings(tmp_path: Path) -> None:
    (tmp_path / "calc.py").write_text("import math\n" + FLOAT_EQ)
    (tmp_path / "api").mkdir()
    (tmp_path / "api" / "users.ts").write_text(UNDOCUMENTED_TS)

    results = CodeReviewWorkflow().execute_full_review(tmp_path)

    locations = {f["location"] for f in results["findings"]}
    assert {"calc.py", "api/users.ts"} <= locations
    assert results["summary"] != "No issues found during code review."
