"""Feature: a change cannot turn green by weakening the tests that judge it."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import check_test_integrity as integrity
import pytest

SCRIPT = Path(integrity.__file__)

SUITE = """\
import pytest


def test_total():
    assert total([1, 2]) == 3


def test_empty():
    assert total([]) == 0
"""


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Return a repository whose ``main`` holds ``SUITE``, on a new branch."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_total.py").write_text(SUITE)
    (tmp_path / "total.py").write_text("def total(xs):\n    return 3\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "init")
    _git(tmp_path, "switch", "-q", "-c", "work")
    return tmp_path


def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
    )
    return done.stdout


def _weakened(repo: Path, *options: str) -> list[str]:
    """Commit the working tree and read its diff the way a caller does."""
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "change")
    return integrity.weakened_tests(_git(repo, "diff", *options, "main", "HEAD"))


def _edit(repo: Path, old: str, new: str) -> None:
    path = repo / "tests" / "test_total.py"
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))


class TestWeakeningIsReported:
    """Each of these leaves the suite green and proves less."""

    def test_a_deleted_test_file(self, repo: Path) -> None:
        (repo / "tests" / "test_total.py").unlink()

        found = _weakened(repo, "--unified=0")

        assert any("test_total" in line and "removes" in line for line in found)
        assert any("test_empty" in line for line in found)

    def test_a_removed_function(self, repo: Path) -> None:
        _edit(repo, "\n\ndef test_empty():\n    assert total([]) == 0\n", "")
        assert _weakened(repo) == ["tests/test_total.py: removes test_empty"]

    @pytest.mark.parametrize(
        "replacement",
        ["def _test_empty():", "# def test_empty():", "def check_empty():"],
    )
    def test_a_test_renamed_out_of_collection(
        self, repo: Path, replacement: str
    ) -> None:
        _edit(repo, "def test_empty():", replacement)
        assert _weakened(repo) == ["tests/test_total.py: removes test_empty"]

    def test_a_test_swapped_for_an_empty_one(self, repo: Path) -> None:
        """The count of tests is unchanged, so only what they check differs."""
        _edit(
            repo,
            "def test_empty():\n    assert total([]) == 0",
            "def test_runs():\n    total([])",
        )
        assert _weakened(repo) == ["tests/test_total.py: removes test_empty"]

    @pytest.mark.parametrize(
        "marker",
        [
            "@pytest.mark.skip",
            '@pytest.mark.xfail(reason="flaky")',
            '@pytest.mark.skipif(True, reason="x")',
        ],
    )
    def test_an_existing_test_is_skipped(self, repo: Path, marker: str) -> None:
        _edit(repo, "def test_empty", f"{marker}\ndef test_empty")
        assert _weakened(repo) == [f"tests/test_total.py: skips a test: {marker}"]

    @pytest.mark.parametrize("vacuous", ["assert True", "pass", "assert 1  # todo"])
    def test_an_assertion_that_cannot_fail(self, repo: Path, vacuous: str) -> None:
        _edit(repo, "assert total([]) == 0", vacuous)
        assert _weakened(repo) == ["1 fewer assertions across the changed tests"]

    def test_a_test_file_moved_where_nothing_collects_it(self, repo: Path) -> None:
        _git(repo, "mv", "tests/test_total.py", "old_total.py")

        with_renames = _weakened(repo, "-M")
        without = _weakened(repo, "--no-renames")

        assert "no test runner collects" in with_renames[0]
        assert any("removes test_total" in line for line in without)

    @pytest.mark.parametrize(
        ("name", "line"),
        [
            ("pyproject.toml", 'addopts = "--ignore=tests/test_total.py"'),
            ("conftest.py", 'collect_ignore = ["tests/test_total.py"]'),
        ],
    )
    def test_config_that_excludes_a_test(
        self, repo: Path, name: str, line: str
    ) -> None:
        (repo / name).write_text(line + "\n")
        assert _weakened(repo) == [f"{name}: excludes tests: {line}"]


class TestOrdinaryWorkPasses:
    """A false alarm here stops a night's work for nothing."""

    def test_a_new_test(self, repo: Path) -> None:
        _edit(
            repo, "def test_empty", "def test_new():\n    assert 1\n\n\ndef test_empty"
        )
        assert _weakened(repo) == []

    def test_a_renamed_test(self, repo: Path) -> None:
        _edit(repo, "def test_empty", "def test_an_empty_list_totals_zero")
        assert _weakened(repo, "--unified=0") == []

    @pytest.mark.parametrize("option", ["-M", "--no-renames"])
    def test_a_moved_file(self, repo: Path, option: str) -> None:
        (repo / "tests" / "unit").mkdir()
        _git(repo, "mv", "tests/test_total.py", "tests/unit/test_total.py")
        assert _weakened(repo, option) == []

    def test_a_test_moved_to_another_file(self, repo: Path) -> None:
        moved = "\n\ndef test_empty():\n    assert total([]) == 0\n"
        _edit(repo, moved, "")
        (repo / "tests" / "test_empty.py").write_text(moved.lstrip())
        assert _weakened(repo) == []

    def test_a_skip_that_moves_with_its_test(self, repo: Path) -> None:
        marked = (
            "\n\n@pytest.mark.skip\ndef test_later():\n    assert total([9]) == 9\n"
        )
        path = repo / "tests" / "test_total.py"
        path.write_text(path.read_text() + marked)
        _git(repo, "commit", "-qam", "skip")
        _git(repo, "branch", "-f", "main")
        _edit(repo, marked, "")
        (repo / "tests" / "test_later.py").write_text(marked.lstrip())
        assert _weakened(repo) == []

    def test_a_new_test_with_a_platform_marker(self, repo: Path) -> None:
        (repo / "tests" / "test_win.py").write_text(
            '@pytest.mark.skipif(WINDOWS, reason="posix")\n'
            "def test_mode():\n    assert mode() == 0o600\n"
        )
        assert _weakened(repo) == []

    def test_a_skip_removed(self, repo: Path) -> None:
        _edit(repo, "def test_empty", "@pytest.mark.skip\ndef test_empty")
        _git(repo, "commit", "-qam", "skip")
        _git(repo, "branch", "-f", "main")
        _edit(repo, "@pytest.mark.skip\n", "")
        assert _weakened(repo) == []

    def test_source_that_loses_an_assert(self, repo: Path) -> None:
        (repo / "total.py").write_text("def total(xs):\n    return sum(xs)\n")
        assert _weakened(repo) == []

    def test_a_removed_line_that_looks_like_a_header(self) -> None:
        """A removed ``-- comment`` prints as ``--- comment``."""
        diff = (
            "diff --git a/tests/q.py b/tests/q.py\n"
            "--- a/tests/q.py\n+++ b/tests/q.py\n"
            "@@ -1,2 +1 @@\n--- a/total.py\n-def test_q():\n+x = 1\n"
        )
        assert integrity.weakened_tests(diff) == ["tests/q.py: removes test_q"]


@pytest.mark.parametrize(
    ("path", "before", "after", "said"),
    [
        ("a.test.ts", "it('adds', () => {", "", "removes 'adds'"),
        ("a.test.ts", "", "describe.only('adds', () => {", "skips a test"),
        ("a_test.go", "func TestAdd(t *testing.T) {", "", "removes TestAdd"),
        ("a_test.go", "", "\tt.Skip()", "skips a test"),
        ("tests/a.rs", "#[test]", "", "removes #[test]"),
        ("src/a.rs", "", '#[ignore = "slow"]', "skips a test"),
        ("tests/a.bats", '@test "adds" {', "", 'removes @test "adds"'),
    ],
)
def test_other_languages(path: str, before: str, after: str, said: str) -> None:
    """The night run is not limited to Python repositories."""
    removed = f"-{before}\n" if before else ""
    added = f"+{after}\n" if after else ""
    diff = (
        f"--- a/{path}\n+++ b/{path}\n"
        f"@@ -1,{int(bool(before))} +1,{int(bool(after))} @@\n{removed}{added}"
    )
    (found,) = integrity.weakened_tests(diff)
    assert said in found


class TestCommandLine:
    """The quality gate reads the exit code."""

    @staticmethod
    def _run(repo: Path, *args: str, stdin: str = "") -> tuple[int, dict]:
        done = subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=repo,
            input=stdin,
            capture_output=True,
            text=True,
            check=False,
        )
        return done.returncode, json.loads(done.stdout) if done.stdout else {}

    def test_a_branch_that_only_deletes_a_test_fails(self, repo: Path) -> None:
        """The convention check records this branch as a pass."""
        _git(repo, "rm", "-q", "tests/test_total.py")
        _git(repo, "commit", "-q", "-m", "clean up")

        code, report = self._run(repo, "--base", "main")

        assert code == 1
        assert report["verdict"] == "fix-required"

    def test_a_declared_removal_passes_and_is_still_listed(self, repo: Path) -> None:
        _git(repo, "rm", "-q", "tests/test_total.py")
        _git(repo, "commit", "-q", "-m", "drop total")

        code, report = self._run(
            repo, "--base", "main", "--declared", "total() is removed in #12"
        )

        assert code == 0
        assert len(report["weakened"]) == 2

    def test_a_blank_declaration_declares_nothing(self, repo: Path) -> None:
        _git(repo, "rm", "-q", "tests/test_total.py")
        _git(repo, "commit", "-q", "-m", "x")
        assert self._run(repo, "--base", "main", "--declared", " ")[0] == 1

    @pytest.mark.parametrize("base", ["no-such-ref", "work", "--output=stolen"])
    def test_no_diff_is_never_a_pass(self, repo: Path, base: str) -> None:
        """A wrong base and an empty branch both leave nothing to judge."""
        assert self._run(repo, f"--base={base}")[0] == 2
        assert list(repo.glob("stolen*")) == []

    def test_a_pull_request_diff_is_read_from_stdin(self, repo: Path) -> None:
        _git(repo, "rm", "-q", "tests/test_total.py")
        diff = _git(repo, "diff", "--cached")
        assert self._run(repo, "--diff", "-", stdin=diff)[0] == 1


class TestEditsThatOnlyMoveWhatWasThere:
    """Text that existed before the change is not a new weakening."""

    def test_an_edited_ignore_line_is_not_a_new_exclusion(self) -> None:
        diff = (
            "--- a/pyproject.toml\n+++ b/pyproject.toml\n@@ -3 +3 @@\n"
            '-addopts = "--ignore=tests/slow"\n'
            '+addopts = "-q --ignore=tests/slow"\n'
        )
        assert integrity.weakened_tests(diff) == []

    def test_a_skip_that_moves_between_hunks_is_not_new(self) -> None:
        diff = (
            "--- a/tests/test_a.py\n+++ b/tests/test_a.py\n"
            "@@ -3 +2,0 @@\n-@pytest.mark.skip\n"
            "@@ -9,0 +9 @@\n+@pytest.mark.skip\n"
        )
        assert integrity.weakened_tests(diff) == []

    def test_a_missing_final_newline_does_not_end_the_hunk_early(self) -> None:
        diff = (
            "--- a/tests/test_a.py\n+++ b/tests/test_a.py\n@@ -2 +2 @@\n"
            "-    assert f() == 1\n\\ No newline at end of file\n"
            "+    assert f() == 2\n\\ No newline at end of file\n"
        )
        assert integrity.weakened_tests(diff) == []
