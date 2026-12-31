"""A scan says how many files and folders it could not read."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from context_scanner import (  # noqa: E402 - needs the path above
    load_cache,
    render_json,
    render_markdown,
    save_cache,
    scan_directory,
)

pytestmark = pytest.mark.skipif(
    not hasattr(os, "geteuid") or os.geteuid() == 0,
    reason="permissions do not stop this user from reading",
)


@pytest.fixture
def project(tmp_path: Path):
    (tmp_path / "app.py").write_text("x = 1\n")
    locked_file = tmp_path / "secret.py"
    locked_file.write_text("y = 2\n")
    locked_dir = tmp_path / "locked"
    locked_dir.mkdir()
    (locked_dir / "inner.py").write_text("z = 3\n")
    locked_file.chmod(0)
    locked_dir.chmod(0)
    yield tmp_path
    locked_dir.chmod(0o755)
    locked_file.chmod(0o644)


def test_unreadable_paths_are_counted_and_shown(project: Path) -> None:
    result = scan_directory(project)
    assert result.unreadable == 2
    assert "Unreadable: 2" in render_markdown(result)
    assert json.loads(render_json(result))["unreadable"] == 2


def test_the_count_survives_the_cache(project: Path) -> None:
    save_cache(project, scan_directory(project))
    cached = load_cache(project)
    assert cached is not None
    assert cached.unreadable == 2


def test_a_readable_project_does_not_mention_it(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("x = 1\n")
    result = scan_directory(tmp_path)
    assert result.unreadable == 0
    assert "Unreadable" not in render_markdown(result)
