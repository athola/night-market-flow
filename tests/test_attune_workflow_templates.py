"""The workflows attune gives a new project pass the scan /update-ci runs."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins/sanctum/scripts"))

import ci_improvements as scan

TEMPLATES = ROOT / "plugins/attune/templates"
LANGUAGES = sorted(p.parent.name for p in TEMPLATES.glob("*/workflows"))


@pytest.mark.parametrize("language", LANGUAGES)
def test_templates_have_no_pipeline_weakness(language: str, tmp_path: Path) -> None:
    target = tmp_path / ".github/workflows"
    target.mkdir(parents=True)
    for template in (TEMPLATES / language / "workflows").glob("*.template"):
        text = template.read_text().replace("{{PACKAGE_MANAGER}}", "npm")
        (target / template.stem).write_text(text.replace("{{PYTHON_VERSION}}", "3.12"))
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    project = scan.Project(tmp_path)
    assert project.workflows, "nothing was rendered"
    assert scan.pipeline_findings(project) == []


def test_every_language_is_covered() -> None:
    assert LANGUAGES == ["python", "rust", "typescript"]
