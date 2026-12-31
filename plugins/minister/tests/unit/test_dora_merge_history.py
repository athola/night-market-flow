"""Deployments in a merge-commit history, and the failure labels queried."""

from __future__ import annotations

import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from minister.dora_metrics import (
    DEFAULT_FAILURE_LABEL,
    _gh_issue_list_args,
    collect_deployments_from_git,
)

NOW = datetime.now(timezone.utc).replace(microsecond=0)


def _git(repo: Path, *args: str, when: datetime = NOW) -> None:
    subprocess.run(
        ["git", "-c", "user.name=a", "-c", "user.email=a@example.com", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        env={
            "PATH": "/usr/bin:/bin",
            "HOME": str(repo),
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_AUTHOR_DATE": when.isoformat(),
            "GIT_COMMITTER_DATE": when.isoformat(),
        },
    )


@pytest.fixture
def merged_repo(tmp_path: Path) -> Path:
    """A branch written 20 and 15 days ago, merged now."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(
        tmp_path,
        "commit",
        "--allow-empty",
        "-qm",
        "base",
        when=NOW - timedelta(days=25),
    )
    _git(tmp_path, "checkout", "-q", "-b", "feature")
    for days, message in ((20, "first"), (15, "second")):
        _git(
            tmp_path,
            "commit",
            "--allow-empty",
            "-qm",
            message,
            when=NOW - timedelta(days=days),
        )
    _git(tmp_path, "checkout", "-q", "main")
    _git(tmp_path, "merge", "-q", "--no-ff", "feature", "-m", "merge")
    return tmp_path


def test_a_merge_is_one_deployment_dated_when_it_landed(merged_repo: Path) -> None:
    """Lead time runs from the first commit to the merge, 20 days here."""
    result = collect_deployments_from_git("main", window_days=10, cwd=merged_repo)

    assert not result.partial, result.warnings
    (event,) = result.events
    assert event.deployed_at == NOW
    assert event.deployed_at - event.commit_at == timedelta(days=20)


def test_default_labels_cover_both_bug_label_names() -> None:
    """`gh --label` joins names with AND, so the OR goes in the search."""
    args = _gh_issue_list_args(DEFAULT_FAILURE_LABEL, "2026-01-01")

    assert args[args.index("--search") + 1] == (
        'created:>=2026-01-01 label:"bug","bugfix"'
    )
    assert "--label" not in args
