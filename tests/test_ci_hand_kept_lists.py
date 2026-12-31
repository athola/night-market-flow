"""Guard that every hand-kept plugin list in CI still matches the tree.

Four lists were written out by hand and drifted as plugins were added:

- ``.pre-commit-config.yaml`` carried one ``validate-<name>-plugin`` hook
  per plugin, 19 hooks for 23 plugins. cartograph, gauntlet, herald and
  oracle could change their manifests with no structural check at all.
- ``python39-compat.yml`` named the hooks directories it lints and
  triggers on. herald and hookify ship Python hooks and were in neither
  list, so a PEP 604 union in either reached system Python 3.9 unchecked.
- The ``check-json-utils-drift`` pre-commit trigger watched
  ``hooks/session-start.sh``, while the vendored copies it compares live
  at ``hooks/shared/json_utils.sh``. Editing a copy never ran the check,
  and no workflow ran it either.

Each test derives the expected set from the directory tree, so adding a
plugin or a vendored copy fails here until the list that should cover it
does.
"""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
from fnmatch import fnmatch
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
PRECOMMIT = REPO_ROOT / ".pre-commit-config.yaml"
WORKFLOWS = REPO_ROOT / ".github" / "workflows"
PY39_WORKFLOW = WORKFLOWS / "python39-compat.yml"
DRIFT_SCRIPT = "scripts/shared/check-json-utils-drift.sh"


def _load_glob_translator():
    """Reuse the GitHub ``paths:`` translator the ecosystem guard defines."""
    path = Path(__file__).parent / "test_ci_covers_ecosystem_gates.py"
    spec = importlib.util.spec_from_file_location("_ecosystem_gates", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module._github_glob_to_regex


_github_glob_to_regex = _load_glob_translator()


def _workflow(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _trigger_paths(workflow: dict, event: str) -> list[re.Pattern[str]]:
    # PyYAML reads a bare `on:` key as the boolean True.
    triggers = workflow.get("on") or workflow[True]
    # An event with no filter runs for every path.
    patterns = (triggers[event] or {}).get("paths", ["**"])
    return [_github_glob_to_regex(p) for p in patterns]


def _precommit_hooks() -> list[dict]:
    config = yaml.safe_load(PRECOMMIT.read_text(encoding="utf-8"))
    return [hook for repo in config["repos"] for hook in repo["hooks"]]


def _plugins() -> list[str]:
    return sorted(
        p.name
        for p in (REPO_ROOT / "plugins").iterdir()
        if (p / ".claude-plugin" / "plugin.json").is_file()
    )


def _plugins_with_python_hooks() -> list[str]:
    return sorted(
        name
        for name in _plugins()
        if any(
            "__pycache__" not in f.parts
            for f in (REPO_ROOT / "plugins" / name / "hooks").glob("**/*.py")
        )
    )


def _vendored_json_utils() -> list[str]:
    tracked = subprocess.run(
        ["git", "ls-files", "plugins/*/hooks/shared/json_utils.sh"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    return sorted(tracked)


# --------------------------------------------------------------------------
# 2a: plugin structure validation reaches every plugin
# --------------------------------------------------------------------------


def test_the_tree_has_plugins() -> None:
    assert len(_plugins()) > 20


@pytest.mark.parametrize("plugin", _plugins())
def test_plugin_validation_hook_covers_every_plugin(plugin: str) -> None:
    """GIVEN a plugin with a manifest
    WHEN its manifest is staged
    THEN some pre-commit hook running validate_plugin.py fires on it.
    """
    manifest = f"plugins/{plugin}/.claude-plugin/plugin.json"
    validators = [
        hook
        for hook in _precommit_hooks()
        if "validate_plugin.py" in hook.get("entry", "")
        or "validate_staged_plugins.py" in hook.get("entry", "")
    ]
    assert validators, "no pre-commit hook runs validate_plugin.py"
    assert any(re.search(hook.get("files", ""), manifest) for hook in validators), (
        f"no plugin validation hook triggers on {manifest}"
    )


# --------------------------------------------------------------------------
# 2b: python39-compat.yml reaches every plugin that ships Python hooks
# --------------------------------------------------------------------------


def test_some_plugins_ship_python_hooks() -> None:
    assert len(_plugins_with_python_hooks()) > 10


@pytest.mark.parametrize("event", ["push", "pull_request"])
@pytest.mark.parametrize("plugin", _plugins_with_python_hooks())
def test_python39_trigger_covers_every_python_hooks_dir(
    plugin: str, event: str
) -> None:
    filters = _trigger_paths(_workflow(PY39_WORKFLOW), event)
    probe = f"plugins/{plugin}/hooks/probe.py"
    assert any(f.match(probe) for f in filters), (
        f"a {event} touching {probe} does not trigger {PY39_WORKFLOW.name}"
    )


@pytest.mark.parametrize("plugin", _plugins_with_python_hooks())
def test_python39_syntax_gate_lints_every_python_hooks_dir(plugin: str) -> None:
    steps = _workflow(PY39_WORKFLOW)["jobs"]["syntax-check"]["steps"]
    command = next(s["run"] for s in steps if "ruff check" in str(s.get("run", "")))
    targets = [tok for tok in command.split() if tok.startswith("plugins/")]
    hooks_dir = f"plugins/{plugin}/hooks/"
    assert any(fnmatch(hooks_dir, t) for t in targets), (
        f"the ruff step does not lint {hooks_dir}; targets are {targets}"
    )


@pytest.mark.parametrize("kind", ["scripts", "core"])
def test_python39_syntax_gate_lints_what_hooks_import_and_users_run(kind: str) -> None:
    steps = _workflow(PY39_WORKFLOW)["jobs"]["syntax-check"]["steps"]
    command = next(s["run"] for s in steps if "ruff check" in str(s.get("run", "")))
    directories = [p for p in (REPO_ROOT / "plugins").glob(f"*/{kind}") if p.is_dir()]
    assert directories
    for path in directories:
        name = f"{path.relative_to(REPO_ROOT)}/"
        assert any(fnmatch(name, target) for target in command.split()), name


def test_python39_matrix_names_exactly_the_plugins_with_python_hooks() -> None:
    """The matrix carries a per-plugin test path, so it stays hand-kept.

    A plugin missing from it ships hooks that system Python 3.9 never
    runs in CI. A plugin listed without Python hooks passes by testing
    nothing relevant.
    """
    matrix = _workflow(PY39_WORKFLOW)["jobs"]["hook-tests"]["strategy"]["matrix"]
    listed = {entry["plugin"] for entry in matrix["include"]}
    assert listed == set(_plugins_with_python_hooks())


def _hooks_untested_on_python39() -> list[str]:
    """Return hooks that no test file in the matrix names."""
    matrix = _workflow(PY39_WORKFLOW)["jobs"]["hook-tests"]["strategy"]["matrix"]
    missed = []
    for entry in matrix["include"]:
        root = REPO_ROOT / "plugins" / entry["plugin"]
        text = ""
        for name in entry["hook_test_path"].split():
            path = root / name
            assert path.exists(), f"{entry['plugin']}: no such test path {name}"
            files = sorted(path.rglob("test_*.py")) if path.is_dir() else [path]
            text += "".join(f.read_text(encoding="utf-8") for f in files)
        missed += [
            f"{entry['plugin']}/{hook.stem}"
            for hook in sorted((root / "hooks").glob("[!_]*.py"))
            if not re.search(rf"\b{re.escape(hook.stem)}\b", text)
        ]
    return missed


def test_python39_matrix_runs_a_test_of_every_hook() -> None:
    """Naming the plugin is not enough: 18 hooks had tests it never ran."""
    assert _hooks_untested_on_python39() == []


# --------------------------------------------------------------------------
# 2c: the checks in .pre-commit-config.yaml run in CI too
# --------------------------------------------------------------------------


def test_ci_runs_every_precommit_check_or_its_own_workflow() -> None:
    """GIVEN the hooks the repo-checks workflow skips
    WHEN each is looked up
    THEN it is a real hook, and only checks another workflow runs are skipped.

    A hook runs on the committer's machine, and only if it is installed
    there. A commit made on the website reaches master unchecked.
    """
    job = _workflow(WORKFLOWS / "repo-checks.yml")["jobs"]["repo-checks"]
    step = next(s for s in job["steps"] if "pre-commit run" in str(s.get("run")))
    assert "--all-files" in step["run"]
    skipped = set(step["env"]["SKIP"].split(","))
    elsewhere = {
        "run-plugin-typecheck": "typecheck.yml",
        "run-plugin-tests": "plugin-tests.yml",
        "slop-ratchet": "slop-check.yml",
        "capabilities-sync-check": "capabilities-sync.yml",
        "bandit": "security.yml",
        "ruff-format": "lint.yml",
        "ruff-fix": "lint.yml",
        "ruff-check": "lint.yml",
        "test-mods": "plugin-mods.yml",
    }
    # These need the network, or they rewrite local data.
    not_for_ci = {
        "check-ruff-version",
        "check-pinned-versions",
        "memory-palace-maintenance",
    }
    assert skipped == set(elsewhere) | not_for_ci
    assert skipped <= {hook["id"] for hook in _precommit_hooks()}
    assert all((WORKFLOWS / name).is_file() for name in elsewhere.values())


def test_the_mods_workflow_cannot_pass_without_testing_a_mod() -> None:
    """GIVEN the workflow that tests plugin mods
    WHEN its install step leaves no claude CLI behind
    THEN the job fails, because `make test-mods` alone would skip and pass.
    """
    workflow = _workflow(WORKFLOWS / "plugin-mods.yml")
    steps = [s for job in workflow["jobs"].values() for s in job["steps"]]
    runs = "\n".join(str(s.get("run", "")) for s in steps)
    assert "make test-mods REQUIRE_CLAUDE=1" in runs
    assert re.search(r"npm install .*@anthropic-ai/claude-code@\d+\.\d+\.\d+", runs)


@pytest.mark.parametrize("event", ["push", "pull_request"])
def test_the_mods_workflow_runs_when_a_mod_changes(event: str) -> None:
    filters = _trigger_paths(_workflow(WORKFLOWS / "plugin-mods.yml"), event)
    for probe in (
        "plugins/new/hooks/hooks.json",
        "plugins/new/hooks/band.ts",
        "plugins/new/mod-tests/band.test.ts",
        "plugins/new/types/index.d.ts",
        "plugins/new/.claude-plugin/plugin.json",
        "Makefile",
    ):
        assert any(f.match(probe) for f in filters), f"{event} skips {probe}"


@pytest.mark.parametrize(
    ("path", "selected"),
    [
        ("plugins/new/hooks/hooks.json", True),
        ("plugins/new/hooks/band.tsx", True),
        ("plugins/new/mod-tests/band.test.ts", True),
        ("plugins/new/types/index.d.ts", True),
        ("plugins/new/hooks/guard.py", False),
        ("plugins/new/skills/types/notes.ts", False),
    ],
)
def test_the_mods_hook_runs_on_what_the_kit_reads(path: str, selected: bool) -> None:
    (hook,) = [h for h in _precommit_hooks() if h["id"] == "test-mods"]
    assert bool(re.search(hook["files"], path)) is selected


def test_a_pull_request_cannot_evict_a_waiting_book_deploy() -> None:
    """GitHub keeps one waiting run per concurrency group and cancels the rest."""
    group = _workflow(WORKFLOWS / "deploy-book.yml")["concurrency"]["group"]
    assert "github.ref" in group


def test_the_slop_ratchet_scores_a_renamed_and_edited_document(tmp_path: Path) -> None:
    """GIVEN a branch that moves a document and rewrites part of it
    WHEN the ratchet step lists the changed markdown
    THEN the scorer gets the new path and never the deleted one.
    """
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(HOME=str(tmp_path), BASE_REF="base")

    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            cwd=repo,
            env=env,
            check=True,
            capture_output=True,
        )

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "old.md").write_text("".join(f"line {n}\n" for n in range(40)))
    (repo / "gone.md").write_text("short lived\n")
    git("init", "-q")
    git("add", ".")
    git("commit", "-q", "-m", "base")
    git("update-ref", "refs/remotes/origin/base", "HEAD")
    git("mv", "old.md", "new.md")
    git("rm", "-q", "gone.md")
    with (repo / "new.md").open("a") as handle:
        handle.write("one more line\n")
    git("add", ".")
    git("commit", "-q", "-m", "move")

    stubs = tmp_path / "bin"
    stubs.mkdir()
    (stubs / "uv").write_text('#!/bin/sh\necho "$@"\n')
    (stubs / "uv").chmod(0o755)
    env["PATH"] = f"{stubs}:{env['PATH']}"
    (step,) = [
        s
        for s in _workflow(WORKFLOWS / "slop-check.yml")["jobs"]["slop-check"]["steps"]
        if s.get("id") == "ratchet"
    ]
    done = subprocess.run(
        ["bash", "-e", "-c", step["run"]],
        cwd=repo,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "new.md" in done.stdout
    assert "old.md" not in done.stdout
    assert "gone.md" not in done.stdout


def test_repo_checks_run_on_every_pull_request() -> None:
    probe = "any/file.txt"
    filters = _trigger_paths(_workflow(WORKFLOWS / "repo-checks.yml"), "pull_request")
    assert any(f.match(probe) for f in filters)


# --------------------------------------------------------------------------
# 2d: the json_utils.sh drift check runs whenever a copy changes
# --------------------------------------------------------------------------


def test_json_utils_has_vendored_copies() -> None:
    assert len(_vendored_json_utils()) >= 2


def test_drift_script_compares_every_vendored_copy() -> None:
    script = (REPO_ROOT / DRIFT_SCRIPT).read_text(encoding="utf-8")
    listed = sorted(re.findall(r'"(plugins/[^"]+/json_utils\.sh)"', script))
    assert listed == _vendored_json_utils()


def test_drift_hook_triggers_on_every_copy() -> None:
    hook = next(h for h in _precommit_hooks() if h["id"] == "check-json-utils-drift")
    watched = [
        "scripts/shared/json_utils.sh",
        DRIFT_SCRIPT,
        *_vendored_json_utils(),
    ]
    missed = [path for path in watched if not re.search(hook["files"], path)]
    assert not missed, f"check-json-utils-drift does not fire on {missed}"


def _workflows_running_drift_script() -> list[Path]:
    return [
        path
        for path in sorted(WORKFLOWS.glob("*.y*ml"))
        if DRIFT_SCRIPT in path.read_text(encoding="utf-8")
    ]


def test_a_workflow_runs_the_drift_script() -> None:
    assert _workflows_running_drift_script(), (
        f"no workflow runs {DRIFT_SCRIPT}; the check exists only on "
        "contributors' machines"
    )


@pytest.mark.parametrize("event", ["push", "pull_request"])
def test_drift_workflow_triggers_on_every_copy(event: str) -> None:
    for path in _workflows_running_drift_script():
        filters = _trigger_paths(_workflow(path), event)
        watched = ["scripts/shared/json_utils.sh", *_vendored_json_utils()]
        missed = [p for p in watched if not any(f.match(p) for f in filters)]
        assert not missed, f"{path.name} {event} filter misses {missed}"


# --------------------------------------------------------------------------
# 2e: a gate runs when any file it reads changes
# --------------------------------------------------------------------------

READ_BY_WORKFLOW = [
    # tests/unit/test_project_rename.py greps every tracked file.
    ("ecosystem-tests.yml", "README.md"),
    ("ecosystem-tests.yml", "docs/api-overview.md"),
    ("ecosystem-tests.yml", "book/src/getting-started/installation.md"),
    ("ecosystem-tests.yml", ".claude-plugin/marketplace.json"),
    ("ecosystem-tests.yml", "plugins/leyline/.claude-plugin/plugin.json"),
    ("ecosystem-tests.yml", ".pre-commit-config.yaml"),
    # A lock file decides which stubs mypy reads and which ruff runs.
    ("typecheck.yml", "plugins/gauntlet/uv.lock"),
    ("typecheck.yml", "pyproject.toml"),
    ("lint.yml", "uv.lock"),
    # Hooks import these, and users run them under system Python.
    ("python39-compat.yml", "plugins/leyline/scripts/migrate_marketplace.py"),
    ("python39-compat.yml", "plugins/hookify/core/runner.py"),
    ("python39-compat.yml", "tests/test_hooks_import_without_project_deps.py"),
    ("python39-compat.yml", "plugins/leyline/tests/test_migrate_marketplace.py"),
    ("capabilities-sync.yml", "scripts/capabilities-sync-check.sh"),
]


@pytest.mark.parametrize("event", ["push", "pull_request"])
@pytest.mark.parametrize(("name", "path"), READ_BY_WORKFLOW)
def test_a_workflow_runs_when_a_file_it_reads_changes(
    name: str, path: str, event: str
) -> None:
    workflow = _workflow(WORKFLOWS / name)
    triggers = workflow.get("on") or workflow[True]
    if (name, event) == ("capabilities-sync.yml", "push"):
        assert event not in triggers, "it comments on a pull request"
        return
    assert (REPO_ROOT / path).is_file(), f"{path} moved"
    assert any(f.match(path) for f in _trigger_paths(workflow, event)), (
        f"a {event} touching {path} does not trigger {name}"
    )


@pytest.mark.parametrize(
    ("hook_id", "path"),
    [
        ("run-plugin-tests", "plugins/leyline/hooks/hooks.json"),
        ("run-plugin-tests", "plugins/egregore/scripts/watchdog.sh"),
        ("run-plugin-tests", "plugins/gauntlet/uv.lock"),
        ("run-plugin-typecheck", "plugins/gauntlet/uv.lock"),
    ],
)
def test_a_commit_hook_runs_when_a_file_it_reads_changes(
    hook_id: str, path: str
) -> None:
    hook = next(h for h in _precommit_hooks() if h["id"] == hook_id)
    assert (REPO_ROOT / path).is_file(), f"{path} moved"
    assert re.search(hook["files"], path), f"{hook_id} does not fire on {path}"


@pytest.mark.parametrize(
    ("plugin", "test_file"),
    [
        ("leyline", "tests/test_migrate_marketplace.py"),
        ("hookify", "tests/test_hookify_check.py"),
    ],
)
def test_scripts_users_run_directly_are_tested_on_python39(
    plugin: str, test_file: str
) -> None:
    matrix = _workflow(PY39_WORKFLOW)["jobs"]["hook-tests"]["strategy"]["matrix"]
    (entry,) = [e for e in matrix["include"] if e["plugin"] == plugin]
    assert test_file in entry["hook_test_path"].split()
