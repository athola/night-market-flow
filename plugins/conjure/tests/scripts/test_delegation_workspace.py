"""The caller's own measurement of what a delegate changed."""

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "scripts"))

from delegation_workspace import changed_paths, snapshot  # noqa: E402 - see above


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=root,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Build a repository with one commit and one file already modified."""
    _git(tmp_path, "init", "-q")
    for name in ("clean.py", "dirty.py", "gone.py"):
        (tmp_path / name).write_text("one\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "start", "--no-gpg-sign")
    (tmp_path / "dirty.py").write_text("edited by the caller\n")
    return tmp_path


class TestChangedPaths:
    """Changes are measured from the tree, never read from the delegate."""

    def test_an_untouched_tree_reports_nothing(self, repo: Path) -> None:
        """Given the caller's own edits only, then none is blamed on the run."""
        before = snapshot(repo)

        assert changed_paths(before, snapshot(repo)) == ()

    def test_new_edited_and_deleted_files_are_all_named(self, repo: Path) -> None:
        """Given one of each, then all three are reported, sorted."""
        before = snapshot(repo)
        (repo / "clean.py").write_text("two\n")
        (repo / "pkg").mkdir()
        (repo / "pkg" / "new file.py").write_text("x\n")
        (repo / "gone.py").unlink()

        assert changed_paths(before, snapshot(repo)) == (
            "clean.py",
            "gone.py",
            "pkg/new file.py",
        )

    def test_a_file_the_caller_had_already_modified_is_still_watched(
        self, repo: Path
    ) -> None:
        """Given a dirty file, then a second edit to it is seen."""
        before = snapshot(repo)
        (repo / "dirty.py").write_text("edited by the delegate instead\n")

        assert changed_paths(before, snapshot(repo)) == ("dirty.py",)

    def test_discarding_the_callers_edit_is_a_change(self, repo: Path) -> None:
        """Given a delegate that reverts a dirty file, then it is reported."""
        before = snapshot(repo)
        _git(repo, "checkout", "--", "dirty.py")

        assert changed_paths(before, snapshot(repo)) == ("dirty.py",)

    def test_a_commit_made_during_the_run_is_reported(self, repo: Path) -> None:
        """Given work committed by the delegate, then a clean tree hides nothing."""
        before = snapshot(repo)
        (repo / "clean.py").write_text("two\n")
        _git(repo, "commit", "-qm", "sneaky", "--no-gpg-sign", "clean.py")

        assert "HEAD" in changed_paths(before, snapshot(repo))

    def test_a_run_from_a_subdirectory_sees_the_whole_repository(
        self, repo: Path
    ) -> None:
        """Given a nested working directory, then a sibling edit is seen."""
        nested = repo / "pkg"
        nested.mkdir()
        before = snapshot(nested)
        (repo / "clean.py").write_text("two\n")

        assert changed_paths(before, snapshot(nested)) == ("clean.py",)

    def test_a_hook_environment_does_not_redirect_the_measurement(
        self, repo: Path, tmp_path_factory, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Given GIT_DIR from an outer hook, then the named tree is still read."""
        other = tmp_path_factory.mktemp("other")
        _git(other, "init", "-q")
        before = snapshot(repo)
        monkeypatch.setenv("GIT_DIR", str(other / ".git"))
        (repo / "clean.py").write_text("two\n")

        assert changed_paths(before, snapshot(repo)) == ("clean.py",)

    def test_outside_a_repository_nothing_is_claimed(self, tmp_path: Path) -> None:
        """Given no repository, then the answer is unknown and not "no changes"."""
        assert snapshot(tmp_path) is None
        assert changed_paths(None, None) is None
