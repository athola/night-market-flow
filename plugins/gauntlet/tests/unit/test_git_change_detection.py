"""Change detection against real git repositories.

Both the incremental update and blast radius read git output, so the
user's git config and file names decide what they see.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from gauntlet.blast_radius import parse_git_diff_ranges
from gauntlet.graph import GraphStore
from gauntlet.incremental import full_build, get_changed_files, incremental_update


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    root = tmp_path / "repo"
    (root / "sub").mkdir(parents=True)
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "t@example.invalid")
    _git(root, "config", "user.name", "t")
    (root / "sub" / "é.py").write_text("def f():\n    return 1\n")
    (root / "old.py").write_text("def helper():\n    return 1\n")
    (root / "use.py").write_text(
        "from old import helper\n\n\ndef solo():\n    return helper()\n"
    )
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "base")
    return root


@pytest.mark.parametrize(
    "setting",
    [
        ("diff.noprefix", "true"),
        ("diff.mnemonicprefix", "true"),
        ("color.ui", "always"),
        ("diff.external", "true"),
        ("diff.relative", "true"),
    ],
)
def test_diff_ranges_ignore_user_git_config(
    repo: Path, monkeypatch: pytest.MonkeyPatch, setting: tuple[str, str]
) -> None:
    _git(repo, "config", *setting)
    (repo / "sub" / "é.py").write_text("def f():\n    return 2\n")
    monkeypatch.chdir(repo / "sub")

    assert parse_git_diff_ranges() == {"sub/é.py": [(2, 2)]}


def test_changed_files_include_non_ascii_and_untracked_names(repo: Path) -> None:
    (repo / "sub" / "é.py").write_text("def f():\n    return 2\n")
    (repo / "sub" / "ü_new.py").write_text("def g():\n    return 1\n")

    changed = get_changed_files("HEAD", cwd=str(repo))

    assert sorted(changed) == ["sub/é.py", "sub/ü_new.py"]


def _targets(graph: GraphStore) -> list[str]:
    rows = graph._conn.execute("SELECT target_qn FROM edges WHERE kind = 'CALLS'")
    return [row[0] for row in rows]


def test_rename_leaves_no_edge_to_the_old_path(repo: Path, tmp_path: Path) -> None:
    graph = GraphStore(tmp_path / "graph.db")
    full_build(str(repo), graph)
    old_target = f"{repo / 'old.py'}::helper"
    assert old_target in _targets(graph)

    _git(repo, "mv", "old.py", "new.py")
    incremental_update(str(repo), graph)

    assert old_target not in _targets(graph)
    graph.close()


def test_deleted_untracked_file_leaves_the_graph(repo: Path, tmp_path: Path) -> None:
    graph = GraphStore(tmp_path / "graph.db")
    scratch = repo / "scratch.py"
    scratch.write_text("def s():\n    return 1\n")
    full_build(str(repo), graph)
    assert str(scratch) in graph.get_file_paths()

    scratch.unlink()
    incremental_update(str(repo), graph)

    assert str(scratch) not in graph.get_file_paths()
    graph.close()


def test_incremental_skips_what_a_full_build_skips(repo: Path, tmp_path: Path) -> None:
    graph = GraphStore(tmp_path / "graph.db")
    skipped_dirs = ("node_modules", ".hidden")
    for directory in skipped_dirs:
        (repo / directory).mkdir()
        (repo / directory / "dep.py").write_text("def d():\n    return 1\n")
    _git(repo, "add", *skipped_dirs)
    _git(repo, "commit", "-qm", "vendor")
    full_build(str(repo), graph)
    # One tracked file edited and one untracked file added in each.
    for directory in skipped_dirs:
        (repo / directory / "dep.py").write_text("def d():\n    return 2\n")
        (repo / directory / "new_dep.py").write_text("def n():\n    return 1\n")

    incremental_update(str(repo), graph)

    skipped = [p for p in graph.get_file_paths() if "dep.py" in p]
    assert skipped == []
    graph.close()
