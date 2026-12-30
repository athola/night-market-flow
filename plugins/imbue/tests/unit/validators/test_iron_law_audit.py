"""The Iron Law audit runs git itself and gives the validator's verdict.

``validators/iron_law.py`` reads git log output on stdin and starts no
process, which keeps it clean under bandit. ``scripts/iron_law_audit.sh`` is
the one command a session runs: it resolves the base, runs git log with the
validator's own arguments, and exits with the validator's code.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "iron_law_audit.sh"
VALIDATOR = SCRIPT.parents[1] / "validators" / "iron_law.py"


def _git(repo: Path, *args: str, **extra_env: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        env={
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
            "PATH": "/usr/bin:/bin",
            "HOME": str(repo),
            **extra_env,
        },
    )


def _commit(repo: Path, path: str, message: str, **extra_env: str) -> None:
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(f"# {message}\n")
    _git(repo, "add", path)
    _git(repo, "commit", "-q", "-m", message, **extra_env)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    _commit(tmp_path, "README.md", "init")
    _git(tmp_path, "checkout", "-q", "-b", "feature")
    return tmp_path


def _run(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SCRIPT), *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


def test_test_first_branch_passes(repo: Path) -> None:
    _commit(repo, "tests/test_widget.py", "test first")
    _commit(repo, "src/widget.py", "then the code")
    result = _run(repo)
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["verdict"] == "pass"


def test_implementation_first_branch_is_a_violation(repo: Path) -> None:
    _commit(repo, "src/widget.py", "code first")
    _commit(repo, "tests/test_widget.py", "test after")
    result = _run(repo)
    assert result.returncode == 1, result.stdout + result.stderr


def _on_main(repo: Path, *paths: str) -> None:
    """Commit *paths* to main, then restart the feature branch from there."""
    _git(repo, "checkout", "-q", "main")
    for path in paths:
        _commit(repo, path, f"existing {path}")
    _git(repo, "checkout", "-q", "-B", "feature")


def test_editing_old_code_before_its_old_test_is_not_a_violation(repo: Path) -> None:
    """Both files predate the branch, so neither edit says which came first.

    All 66 violations reported for one real branch were this case.
    """
    _on_main(repo, "src/widget.py", "tests/test_widget.py")
    _commit(repo, "src/widget.py", "edit the code")
    _commit(repo, "tests/test_widget.py", "edit the test")
    result = _run(repo)
    assert result.returncode == 0, result.stdout + result.stderr


def test_editing_old_code_without_touching_a_test_is_not_judged(repo: Path) -> None:
    _on_main(repo, "src/widget.py")
    _commit(repo, "src/widget.py", "edit the code")
    result = _run(repo)
    assert result.returncode == 0, result.stdout + result.stderr


def test_new_code_under_a_test_from_before_the_branch_passes(repo: Path) -> None:
    _on_main(repo, "tests/test_widget.py")
    _commit(repo, "src/widget.py", "new code")
    _commit(repo, "tests/test_widget.py", "edit the test")
    result = _run(repo)
    assert result.returncode == 0, result.stdout + result.stderr


def test_a_moved_file_is_not_new_code(repo: Path) -> None:
    _on_main(repo, "src/widget.py", "tests/test_widget.py")
    for old, new in (
        ("src/widget.py", "src/gadget.py"),
        ("tests/test_widget.py", "tests/test_gadget.py"),
    ):
        _git(repo, "mv", old, new)
        _git(repo, "commit", "-q", "-m", f"move {old}")
    result = _run(repo)
    assert result.returncode == 0, result.stdout + result.stderr


def test_new_code_beside_edited_code_is_still_caught(repo: Path) -> None:
    _on_main(repo, "src/widget.py", "tests/test_widget.py")
    _commit(repo, "src/widget.py", "edit the code")
    _commit(repo, "src/gadget.py", "new code first")
    _commit(repo, "tests/test_gadget.py", "its test after")
    result = _run(repo)
    assert result.returncode == 1, result.stdout + result.stderr
    evidence = json.loads(result.stdout)["evidence"]
    assert [row["impl_file"] for row in evidence] == ["src/gadget.py"]


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ("tests/test_widget.py", "src/widget.py", 0),
        ("src/widget.py", "tests/test_widget.py", 1),
    ],
)
def test_a_clock_that_steps_back_does_not_reorder_commits(
    repo: Path, first: str, second: str, expected: int
) -> None:
    """The second commit is dated before the first, as after a clock sync."""
    now = int(time.time())
    _commit(repo, first, "first", GIT_COMMITTER_DATE=f"@{now} +0000")
    _commit(repo, second, "second", GIT_COMMITTER_DATE=f"@{now - 2} +0000")
    result = _run(repo)
    assert result.returncode == expected, result.stdout + result.stderr


def test_the_base_is_found_without_being_named(repo: Path) -> None:
    """With no --base, the merge-base with main is used."""
    _commit(repo, "tests/test_widget.py", "test first")
    _commit(repo, "src/widget.py", "then the code")
    assert _run(repo).returncode == _run(repo, "--base", "main").returncode == 0


def test_an_unknown_base_is_inconclusive_not_a_pass(repo: Path) -> None:
    result = _run(repo, "--base", "no-such-branch")
    assert result.returncode == 2
    assert "no-such-branch" in result.stderr


def test_a_directory_outside_git_is_inconclusive(tmp_path: Path) -> None:
    result = _run(tmp_path)
    assert result.returncode == 2


def test_the_runner_asks_git_for_what_the_validator_parses() -> None:
    """Every argument the validator parses is in the script's git call."""
    spec = importlib.util.spec_from_file_location("_iron_validator", VALIDATOR)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    call = next(
        line
        for line in SCRIPT.read_text().splitlines()
        if "git log" in line and not line.lstrip().startswith("#")
    )
    for arg in module.GIT_LOG_ARGS:
        rendered = arg.replace("--format=", "--format='") + (
            "'" if arg.startswith("--format=") else ""
        )
        assert rendered in call, (arg, call)


def test_an_unknown_argument_is_refused(repo: Path) -> None:
    result = _run(repo, "--bogus")
    assert result.returncode == 2
    assert "usage" in result.stderr
