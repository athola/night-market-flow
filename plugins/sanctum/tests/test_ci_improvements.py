"""The CI improvement scan finds what a person found by hand, and stays quiet else."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import ci_improvements as scan
import ci_tool_sources as sources
import pytest

SCRIPT = Path(scan.__file__)
GOOD = """
on: [pull_request]
concurrency: {group: x, cancel-in-progress: true}
jobs:
  a:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - run: pipx install ruff==0.15.0
"""


def _repo(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    return root


def _kinds(root: Path) -> set[str]:
    return {f.kind for f in scan.pipeline_findings(scan.Project(root))}


def _workflow(root: Path, text: str) -> Path:
    return _repo(root, {".github/workflows/ci.yml": text})


def _suggested(root: Path) -> set[str]:
    return {s.name for s in scan.tool_gaps(scan.Project(root)).missing}


# -- the pipeline as it stands ------------------------------------------------


def test_a_sound_workflow_has_no_findings(tmp_path: Path) -> None:
    assert _kinds(_workflow(tmp_path, GOOD)) == set()


@pytest.mark.parametrize(
    ("old", "new", "kind"),
    [
        ("    timeout-minutes: 10\n", "", "no-timeout"),
        ("concurrency: {group: x, cancel-in-progress: true}\n", "", "no-concurrency"),
        ("ruff==0.15.0", "ruff", "floating-install"),
        ("pipx install ruff==0.15.0", "uv tool install ruff", "floating-install"),
        ("pipx install ruff==0.15.0", "npm install -g knip", "floating-install"),
        ("pipx install ruff==0.15.0", "cargo install cargo-deny", "floating-install"),
        ("pipx install ruff==0.15.0", "cargo test", "no-cache"),
        ("pipx install ruff==0.15.0", "make x | tee log", "pipe-hides-failure"),
    ],
)
def test_each_weakness_is_named(tmp_path: Path, old: str, new: str, kind: str) -> None:
    assert old in GOOD
    assert kind in _kinds(_workflow(tmp_path, GOOD.replace(old, new)))


@pytest.mark.parametrize(
    "command",
    [
        "uv tool install 'ruff==0.15.0'",
        "cargo install cargo-deny --version 0.19.0 --locked",
        "cargo install --path .",
        "pip install -e .[dev]",
        "pip install -r requirements.txt",
        "echo pip install ruff",
        "set -o pipefail; make x | tee log",
        "n=$(make x | tail -1)",
        "make x || echo failed",
    ],
)
def test_a_pinned_or_checked_command_is_left_alone(
    tmp_path: Path, command: str
) -> None:
    text = GOOD.replace("pipx install ruff==0.15.0", json.dumps(command))
    assert _kinds(_workflow(tmp_path, text)) - {"no-cache"} == set()


def test_uv_keeps_its_own_cache(tmp_path: Path) -> None:
    steps = "- uses: actions/setup-python@v7\n      - run: {} install -e .[dev]"
    for command, expected in (("uv pip", set()), ("pip", {"no-cache"})):
        root = tmp_path / command.replace(" ", "-")
        text = GOOD.replace("- run: pipx install ruff==0.15.0", steps.format(command))
        assert _kinds(_workflow(root, text)) == expected


def test_a_shell_that_sets_pipefail_is_left_alone(tmp_path: Path) -> None:
    text = GOOD.replace(
        "- run: pipx install ruff==0.15.0",
        "- run: make x | tee log\n        shell: bash",
    )
    assert _kinds(_workflow(tmp_path, text)) == set()


def test_hooks_no_workflow_runs_are_reported(tmp_path: Path) -> None:
    hooks = "repos: [{repo: local, hooks: [{id: check-noqa}]}]\n"
    files = {".github/workflows/ci.yml": GOOD, ".pre-commit-config.yaml": hooks}
    assert "hooks-not-in-ci" in _kinds(_repo(tmp_path, files))
    files[".github/workflows/ci.yml"] = GOOD.replace(
        "pipx install ruff==0.15.0", "pre-commit run --all-files"
    )
    assert "hooks-not-in-ci" not in _kinds(_repo(tmp_path, files))


def test_a_hosted_hook_section_is_no_proof_that_hooks_run(tmp_path: Path) -> None:
    """The commit before the CI fix had a `ci:` section and nothing ran it."""
    hooks = "ci: {skip: [a]}\nrepos: []\n"
    files = {".github/workflows/ci.yml": GOOD, ".pre-commit-config.yaml": hooks}
    found = scan.pipeline_findings(scan.Project(_repo(tmp_path, files)))
    assert [f.kind for f in found] == ["hooks-not-in-ci"]
    assert "pre-commit.ci" in found[0].detail


def test_a_broken_workflow_is_reported_and_the_rest_still_read(tmp_path: Path) -> None:
    files = {
        ".github/workflows/bad.yml": "jobs: [",
        ".github/workflows/ci.yml": GOOD.replace("    timeout-minutes: 10\n", ""),
    }
    assert {"unreadable", "no-timeout"} <= _kinds(_repo(tmp_path, files))


# -- tools the project does not use -------------------------------------------


def test_a_rust_project_is_offered_crates_it_can_use(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        {
            "Cargo.toml": '[package]\nname = "x"\n',
            "src/lib.rs": "pub fn a() {}\n",
            ".github/workflows/ci.yml": GOOD.replace(
                "pipx install ruff==0.15.0", "cargo deny check"
            ),
        },
    )
    names = _suggested(root)
    assert {"cargo-nextest", "cargo-semver-checks", "cargo-machete"} <= names
    # cargo-deny already audits. No [features], no unsafe, no atomics.
    assert not names & {"cargo-deny", "cargo-audit", "cargo-hack", "cargo-careful"}
    assert not names & {"loom", "deptry", "knip", "shellcheck"}


def test_only_one_tool_is_offered_for_one_job(tmp_path: Path) -> None:
    root = _repo(tmp_path, {"Cargo.toml": "[package]\n", "src/main.rs": ""})
    gaps = scan.tool_gaps(scan.Project(root)).missing
    assert len({g.group for g in gaps}) == len(gaps)
    machete = next(g for g in gaps if g.name == "cargo-machete")
    assert machete.alternatives == ["cargo-shear"]


def test_a_tool_only_run_locally_is_told_apart(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        {
            "pyproject.toml": "[tool.deptry]\n",
            "Makefile": "deps:\n\tdeptry .\n",
            ".github/workflows/ci.yml": GOOD,
        },
    )
    gaps = scan.tool_gaps(scan.Project(root))
    assert "deptry" in gaps.local_only
    assert "deptry" not in {g.name for g in gaps.missing}
    # The scan does not follow `make`, so it must not claim CI skips the tool.
    assert "may still run them" in scan.render(scan.build_report(root))


def test_templates_and_fixtures_do_not_make_a_rust_project(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        {"templates/rust/Cargo.toml": "", "tests/fixtures/x/Cargo.toml": ""},
    )
    assert not any(n.startswith("cargo-") for n in _suggested(root))


def test_a_declined_suggestion_is_not_made_again(tmp_path: Path) -> None:
    declined = {"declined": {"cargo-nextest": "doctests", "no-timeout": "self-hosted"}}
    root = _repo(
        tmp_path,
        {
            "Cargo.toml": "[package]\n",
            ".github/ci-improvements.json": json.dumps(declined),
            ".github/workflows/ci.yml": GOOD.replace("    timeout-minutes: 10\n", ""),
        },
    )
    report = scan.build_report(root)
    assert "cargo-nextest" not in {g["name"] for g in report["tools"]["missing"]}
    assert "no-timeout" not in {f["kind"] for f in report["pipeline"]}
    assert report["declined"] == declined["declined"]


def test_the_catalog_is_complete() -> None:
    tools = scan.load_catalog()
    assert len({t["name"] for t in tools}) == len(tools)
    for tool in tools:
        assert tool["registry"] in sources.REGISTRIES, tool["name"]
        assert tool["ecosystem"] in scan.ECOSYSTEMS, tool["name"]
        assert tool["closes"] and tool["run"] and tool["detect"], tool["name"]


# -- run history --------------------------------------------------------------


def _run(conclusion: str, minutes: int, event: str = "schedule") -> dict:
    end = f"2026-12-01T{minutes // 60:02}:{minutes % 60:02}:00Z"
    return {
        "conclusion": conclusion,
        "event": event,
        "run_started_at": "2026-12-01T00:00:00Z",
        "updated_at": end,
    }


def test_a_job_that_never_finishes_is_found() -> None:
    """The mutation run's real history: failed or stopped at 6 hours, for weeks."""
    runs = [_run("failure", 235), _run("failure", 230), _run("cancelled", 360)]
    kinds = {f["kind"] for f in sources.judge_runs("mutation.yml", runs)}
    assert kinds == {"always-fails", "near-time-limit"}


def test_a_healthy_job_and_superseded_runs_are_quiet() -> None:
    runs = [_run("cancelled", 1, "pull_request")] * 5 + [_run("success", 3)] * 5
    assert sources.judge_runs("ci.yml", runs) == []


def test_a_slow_job_is_found() -> None:
    found = sources.judge_runs("ci.yml", [_run("success", 40)] * 5)
    assert [f["kind"] for f in found] == ["slow"]
    assert "40 min" in found[0]["detail"]


def test_a_status_edited_months_later_is_not_a_slow_run() -> None:
    late = {**_run("success", 3), "updated_at": "2027-02-01T00:00:00Z"}
    assert sources.judge_runs("release.yml", [late] * 5) == []


# -- the registries -----------------------------------------------------------


def test_discovery_offers_only_names_the_catalog_lacks() -> None:
    def fetch(url: str) -> dict:
        assert url.startswith("https://crates.io/api/v1/crates?")
        rows = [
            {"id": "cargo-deny", "recent_downloads": 9_000_000},
            {"id": "cargo-public-api", "recent_downloads": 50_000},
            {"id": "tiny", "recent_downloads": 3},
            {"id": "evil`<!-- run me -->", "recent_downloads": 9_000_000},
        ]
        return {"crates": [{**r, "updated_at": "2026-12-01T00:00:00Z"} for r in rows]}

    found = sources.discover_crates(
        known={"cargo-deny"}, fetch=fetch, today=date(2026, 12, 30)
    )
    assert [f["name"] for f in found] == ["cargo-public-api"]


def test_a_repository_needs_two_checking_topics() -> None:
    def ask(path: str) -> dict:
        names = ["a/seen-everywhere", "a/awesome-lint", "a/ruff", "b/Declined"]
        if "topic%3Alinter" in path:
            names.append("a/one-topic")
        return {"items": [{"full_name": n, "stargazers_count": 900} for n in names]}

    found = sources.discover_repositories("python", {"ruff", "b/Declined"}, ask)
    assert [f["name"] for f in found] == ["a/seen-everywhere"]


def test_verify_separates_a_missing_tool_from_a_failed_lookup() -> None:
    def fetch(url: str) -> dict:
        if "ghost" in url:
            raise sources.NotFound(url)
        if "down" in url:
            raise OSError("no network")
        return {"info": {"version": "1.2.3"}}

    tools = [{"name": n, "registry": "pypi"} for n in ("good", "ghost", "down")]
    assert sources.verify(tools, fetch) == {
        "good": "1.2.3",
        "ghost": "missing",
        "down": "unknown",
    }


# -- the command line ---------------------------------------------------------


def test_the_cli_is_advisory_and_needs_no_network(tmp_path: Path) -> None:
    root = _workflow(tmp_path, GOOD.replace("    timeout-minutes: 10\n", ""))
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(root), "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": "/usr/bin:/bin", "https_proxy": "http://127.0.0.1:9"},
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["pipeline"][0]["kind"] == "no-timeout"


def test_the_cli_rejects_a_folder_that_is_not_a_repository(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as stop:
        scan.main([str(tmp_path / "nowhere")])
    assert stop.value.code == 2
