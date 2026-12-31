"""The watchdog and the hooks agree on what counts as remaining work."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from _manifest_utils import has_active_work

WATCHDOG = Path(__file__).resolve().parent.parent / "scripts" / "watchdog.sh"

pytestmark = pytest.mark.skipif(shutil.which("jq") is None, reason="needs jq")

MANIFESTS = [
    {"work_items": [{"id": "a", "status": "pending"}]},
    {"work_items": [{"id": "a", "status": "active"}]},
    {"work_items": [{"id": "a", "status": "paused"}]},
    {"work_items": [{"id": "a", "status": "completed"}]},
    {"items": [{"id": "a", "status": "active"}]},
    {"work_items": []},
    {"work_items": [{"id": "a", "status": "active"}], "dismissed_at": "2026-01-01"},
]


@pytest.mark.parametrize("manifest", MANIFESTS, ids=json.dumps)
def test_watchdog_and_hooks_agree_on_active_work(tmp_path: Path, manifest) -> None:
    egregore = tmp_path / ".egregore"
    egregore.mkdir()
    path = egregore / "manifest.json"
    path.write_text(json.dumps({"project_dir": str(tmp_path), **manifest}))
    claude = tmp_path / "claude"
    claude.write_text("#!/bin/sh\n")
    claude.chmod(0o755)

    subprocess.run(
        ["bash", str(WATCHDOG)],
        cwd=tmp_path,
        env={
            "HOME": str(tmp_path),
            "PATH": f"{tmp_path}:{Path(str(shutil.which('jq'))).parent}:/usr/bin:/bin",
        },
        check=True,
    )

    relaunched = "Relaunching" in (egregore / "watchdog.log").read_text()
    assert relaunched is has_active_work(path)
