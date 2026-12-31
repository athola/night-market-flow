"""The task form's answers become labels when an issue is opened."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "issue_form_labels.py"
FORM = yaml.safe_load((ROOT / ".github/ISSUE_TEMPLATE/task.yml").read_text())
DROPDOWNS = {f["id"]: f["attributes"] for f in FORM["body"] if f["type"] == "dropdown"}


def _labels(body: str) -> list[str]:
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        env={**os.environ, "ISSUE_BODY": body},
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)["labels"] if result.stdout else []


def _answer(field: str, answer: str) -> str:
    return f"### {DROPDOWNS[field]['label']}\n\n{answer}\n\n"


def test_each_answer_adds_its_label() -> None:
    body = (
        _answer("type", "bugfix")
        + _answer("plugin", "sanctum, spec-kit")
        + "### Description\n\nIt broke.\n\n"
        + _answer("priority", "high")
        + _answer("effort", "small (under 2 hours)")
    )
    assert _labels(body) == [
        "bugfix",
        "high-priority",
        "plugin:sanctum",
        "plugin:spec-kit",
        "small-effort",
    ]


def test_windows_line_endings_are_read() -> None:
    assert _labels(_answer("type", "docs").replace("\n", "\r\n")) == ["docs"]


@pytest.mark.parametrize(
    ("field", "option"),
    [(f, o) for f, a in DROPDOWNS.items() for o in a["options"]],
)
def test_every_option_has_a_label(field: str, option: str) -> None:
    """An option the script does not know would be dropped without a word."""
    expected = 0 if option.startswith("None (") else 1
    assert len(_labels(_answer(field, option))) == expected


@pytest.mark.parametrize(
    "body",
    [
        "",
        "A plain issue with no form.",
        "### Type\n\nwontfix\n\n### Plugin\n\nnot-a-plugin, ../../etc",
        "### Priority\n\n_No response_\n",
        "### Description\n\nbugfix\n",
    ],
)
def test_only_offered_answers_become_labels(body: str) -> None:
    """Anyone can open an issue, and its text must not name a label freely."""
    assert _labels(body) == []


def test_the_workflow_passes_the_body_as_data() -> None:
    """Interpolated into the script, an issue body would run as shell."""
    text = (ROOT / ".github/workflows/issue-labels.yml").read_text()
    steps = yaml.safe_load(text)["jobs"]["label"]["steps"]
    assert all("github.event" not in step.get("run", "") for step in steps)
