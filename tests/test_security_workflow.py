"""The Security Scan can fail on a high-severity finding, and its comment posts.

Every scanner step carried ``continue-on-error: true``, so no finding
failed the job. The PR comment had no ``pull-requests: write``, and its
``createComment`` was not awaited, so the 403 became an unhandled
rejection the ``catch`` never saw. ``osv-report.json`` was uploaded but
nothing wrote it.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

WORKFLOW = (
    Path(__file__).resolve().parents[1] / ".github" / "workflows" / "security.yml"
)


def _job() -> dict:
    return yaml.safe_load(WORKFLOW.read_text())["jobs"]["security-scan"]


def _step(name: str) -> dict:
    return next(s for s in _job()["steps"] if s.get("name") == name)


def test_a_high_severity_bandit_finding_fails_the_job() -> None:
    gate = _step("Gate on high-severity Bandit findings")
    assert "-lll" in gate["run"]
    assert "|| true" not in gate["run"]
    assert not gate.get("continue-on-error")


def test_findings_in_tests_reach_the_report_the_later_steps_read(
    tmp_path: Path,
) -> None:
    """The tests profile wrote a second report that no step opened."""
    script = _step("Run Bandit security linter")["run"]
    merge = script.split("<<'PY'\n", 1)[1].split("\nPY", 1)[0]
    (tmp_path / "bandit-report.json").write_text('{"results": [{"test_id": "B1"}]}')
    (tmp_path / "bandit-tests-report.json").write_text(
        '{"results": [{"test_id": "B506"}]}'
    )
    subprocess.run([sys.executable, "-c", merge], cwd=tmp_path, check=True)
    report = json.loads((tmp_path / "bandit-report.json").read_text())
    assert [r["test_id"] for r in report["results"]] == ["B1", "B506"]


def test_the_pr_comment_has_permission_to_post() -> None:
    assert _job()["permissions"].get("pull-requests") == "write"


def test_the_pr_comment_awaits_the_api_call() -> None:
    script = _step("Report security results")["with"]["script"]
    assert "await github.rest.issues.createComment" in script


def test_only_reports_a_step_writes_are_uploaded() -> None:
    paths = _step("Upload security scan artifacts")["with"]["path"]
    assert "osv-report.json" not in paths


# The tools the install step puts in .venv, which no step adds to PATH.
VENV_TOOLS = re.compile(r"^\s*(bandit|safety|semgrep)\s", re.MULTILINE)


def test_every_step_that_calls_a_venv_tool_activates_the_venv() -> None:
    """Without the activation the shell finds no such command."""
    callers = [s for s in _job()["steps"] if VENV_TOOLS.search(s.get("run", ""))]
    names = {tool for s in callers for tool in VENV_TOOLS.findall(s["run"])}
    assert names == {"bandit", "safety", "semgrep"}
    for step in callers:
        activation = step["run"].find("source .venv/bin/activate")
        first_call = VENV_TOOLS.search(step["run"]).start()
        assert 0 <= activation < first_call, step["name"]


def test_advisory_scanners_write_the_report_the_summary_reads() -> None:
    """``safety --output`` takes a format, so a path there is a usage error."""
    safety = _step("Run Safety dependency vulnerability scan")
    semgrep = _step("Run Semgrep static analysis")
    script = _step("Report security results")["with"]["script"]
    uploaded = _step("Upload security scan artifacts")["with"]["path"].split()
    for step, flag, report in (
        (safety, "--save-json safety-report.json", "safety-report.json"),
        (semgrep, "--json-output=semgrep-report.json", "semgrep-report.json"),
    ):
        assert flag in step["run"]
        assert report in script
        assert report in uploaded
        # Advisory: the step may fail, and its outcome says that it did.
        assert step["continue-on-error"] is True
        assert "|| true" not in step["run"]
        # A scan that hangs must not use up the job's time and fail it.
        assert step["timeout-minutes"] < _job()["timeout-minutes"]


def test_a_missing_bandit_report_is_never_uploaded_as_a_clean_one() -> None:
    """An empty SARIF upload closes every open code scanning alert."""
    convert = _step("Convert Bandit JSON to SARIF")
    upload = _step("Upload Bandit scan results to GitHub Security tab")
    assert _step("Run Bandit security linter")["id"] == "bandit"
    assert "steps.bandit.outcome == 'success'" in convert["if"]
    assert convert["id"] == "sarif"
    assert "steps.sarif.outcome == 'success'" in upload["if"]


HARNESS = """
const [script, event, existing] = JSON.parse(process.argv[2]);
const calls = { created: [], updated: [], summary: [], warnings: [] };
const issues = {
  listComments: 'listComments',
  createComment: async (a) => { calls.created.push(a.body); },
  updateComment: async (a) => { calls.updated.push([a.comment_id, a.body]); },
};
const github = { rest: { issues }, paginate: async () => existing };
const context = {
  eventName: event, issue: { number: 7 }, repo: { owner: 'o', repo: 'r' },
  serverUrl: 'https://github.com', runId: 1,
};
const core = {
  warning: (m) => calls.warnings.push(m),
  summary: {
    addRaw(t) { calls.summary.push(t); return this; },
    write: async () => {},
  },
};
const AsyncFunction = (async () => {}).constructor;
new AsyncFunction('github', 'context', 'core', 'require', 'process', script)(
  github, context, core, require, process,
).then(() => console.log(JSON.stringify(calls)));
"""

needs_node = pytest.mark.skipif(
    shutil.which("node") is None, reason="node runs the github-script step"
)


def _report(
    tmp_path: Path,
    reports: dict[str, dict],
    event: str = "pull_request",
    existing: list[dict] | None = None,
    **outcomes: str,
) -> dict:
    """Run the report step's script in node against fake GitHub objects."""
    for name, body in reports.items():
        (tmp_path / name).write_text(json.dumps(body))
    harness = tmp_path / "harness.js"
    harness.write_text(HARNESS)
    script = _step("Report security results")["with"]["script"]
    env = {"BANDIT": "success", "SAFETY": "success", "SEMGREP": "success"}
    env.update(outcomes)
    done = subprocess.run(
        ["node", str(harness), json.dumps([script, event, existing or []])],
        cwd=tmp_path,
        env={**os.environ, **{f"{k}_OUTCOME": v for k, v in env.items()}},
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


CLEAN = {
    "bandit-report.json": {"results": []},
    "safety-report.json": {"vulnerabilities": []},
    "semgrep-report.json": {"results": []},
}


def _row(body: str, scanner: str) -> str:
    return next(ln for ln in body.splitlines() if ln.startswith(f"| {scanner}"))


@needs_node
def test_a_scanner_with_no_report_is_shown_as_not_run(tmp_path: Path) -> None:
    reports = {k: v for k, v in CLEAN.items() if k != "semgrep-report.json"}
    calls = _report(tmp_path, reports, SEMGREP="failure")
    (body,) = calls["created"]
    assert "did not finish" in _row(body, "Semgrep")
    assert "0" in _row(body, "Bandit")
    assert "0" in _row(body, "Safety")
    assert calls["summary"] == [body]


@needs_node
def test_a_half_written_report_does_not_hide_the_others(tmp_path: Path) -> None:
    (tmp_path / "safety-report.json").write_text('{"vulnerabilities": [')
    reports = {k: v for k, v in CLEAN.items() if k != "safety-report.json"}
    (body,) = _report(tmp_path, reports)["created"]
    assert "did not finish" in _row(body, "Safety")
    assert "0" in _row(body, "Semgrep")


@needs_node
def test_counts_come_from_each_report(tmp_path: Path) -> None:
    reports = {
        "bandit-report.json": {"results": [{}, {}]},
        "safety-report.json": {"vulnerabilities": [{}, {}, {}]},
        "semgrep-report.json": {"results": [{}]},
    }
    # The Safety step fails on a finding, so that is a full scan. The Semgrep
    # step fails only when the scan itself broke.
    (body,) = _report(tmp_path, reports, SAFETY="failure", SEMGREP="failure")["created"]
    assert "| 2 |" in _row(body, "Bandit")
    assert "| 3 |" in _row(body, "Safety")
    assert "1, incomplete" in _row(body, "Semgrep")


@needs_node
def test_a_failed_bandit_step_marks_its_count(tmp_path: Path) -> None:
    """The tests profile can crash after the first report is written."""
    (body,) = _report(tmp_path, CLEAN, BANDIT="failure")["created"]
    assert "0, incomplete" in _row(body, "Bandit")


@needs_node
def test_a_second_push_updates_the_comment(tmp_path: Path) -> None:
    (first,) = _report(tmp_path, CLEAN)["created"]
    existing = [
        {"id": 3, "user": {"type": "User"}, "body": first},
        {"id": 5, "user": {"type": "Bot"}, "body": first},
    ]
    calls = _report(tmp_path, CLEAN, existing=existing)
    assert calls["created"] == []
    assert [comment_id for comment_id, _ in calls["updated"]] == [5]


@needs_node
def test_a_push_writes_the_summary_and_no_comment(tmp_path: Path) -> None:
    calls = _report(tmp_path, CLEAN, event="push")
    assert len(calls["summary"]) == 1
    assert calls["created"] == calls["updated"] == []
