"""The weekly mutation run tests a slice it can finish, and reaches every file."""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from scripts.mutation_slice import SLICES, pick, sources

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "mutation-testing.yml"


def test_the_slices_cover_every_file_once() -> None:
    files = [f"scripts/f{n:02}.py" for n in range(30)]
    picked = [name for week in range(SLICES) for name in pick(files, week)]
    assert sorted(picked) == files


def test_a_plugin_with_few_files_has_work_every_week() -> None:
    assert all(pick(["src/a.py", "src/b.py"], week) for week in range(60))


def test_vendored_copies_and_tests_are_left_out(tmp_path: Path) -> None:
    for name in (
        "scripts/tool.py",
        "scripts/_vendored_leyline_x.py",
        "src/pkg/core.py",
        "src/pkg/__pycache__/core.py",
        "tests/test_tool.py",
    ):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("X = 1\n")
    assert sources(tmp_path) == ["scripts/tool.py", "src/pkg/core.py"]


def test_the_run_stops_before_the_runner_does() -> None:
    """GitHub stops a job at 360 minutes, and the last step has to run."""
    job = yaml.safe_load(WORKFLOW.read_text())["jobs"]["mutation-test"]
    step = next(s for s in job["steps"] if "mutmut run" in str(s.get("run")))
    budget = int(step["env"]["BUDGET_MINUTES"])
    assert re.search(r'timeout .*"\$\{BUDGET_MINUTES\}m"', step["run"])
    assert budget < job["timeout-minutes"] < 360
