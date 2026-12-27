"""The watchdog stops relaunching a session that makes no progress.

Every tick with an active item and no live session relaunched, with no
count across sessions. The Stop hook's stall bound is per session and a
relaunch is a new session, so an item stuck with an unchanged manifest
(or a ``claude -p`` that fails at once on auth) was relaunched every five
minutes, indefinitely.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

WATCHDOG = Path(__file__).resolve().parent.parent / "scripts" / "watchdog.sh"

pytestmark = pytest.mark.skipif(
    shutil.which("jq") is None, reason="watchdog.sh requires jq"
)


def _setup(tmp_path: Path) -> tuple[Path, Path, dict[str, str]]:
    egregore_dir = tmp_path / ".egregore"
    egregore_dir.mkdir()
    (egregore_dir / "manifest.json").write_text(
        json.dumps({"work_items": [{"id": "wrk_001", "status": "active"}]})
    )
    launches = tmp_path / "launches"
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    stub = fake_bin / "claude"
    stub.write_text(f"#!/bin/sh\nprintf 'x\\n' >> '{launches}'\n")
    stub.chmod(0o755)
    env = {
        **os.environ,
        "EGREGORE_DIR": str(egregore_dir),
        "EGREGORE_MAX_STALLED_RELAUNCHES": "3",
        "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
    }
    return egregore_dir, launches, env


def _launch_count(launches: Path) -> int:
    return len(launches.read_text().splitlines()) if launches.exists() else 0


def _tick(egregore_dir: Path, launches: Path, env: dict[str, str]) -> None:
    """Run one watchdog tick and wait for any session it started to exit."""
    before = _launch_count(launches)
    subprocess.run(["bash", str(WATCHDOG)], env=env, check=True, timeout=30)
    pidfile = egregore_dir / "pid"
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        launched = _launch_count(launches) > before
        if not pidfile.exists() or (launched and not _alive(pidfile)):
            return
        time.sleep(0.05)
    raise AssertionError("stub session did not finish")


def _alive(pidfile: Path) -> bool:
    try:
        os.kill(int(pidfile.read_text().strip()), 0)
    except (ProcessLookupError, ValueError):
        return False
    return True


def test_watchdog_stops_relaunching_after_n_sessions_without_manifest_change(
    tmp_path: Path,
) -> None:
    egregore_dir, launches, env = _setup(tmp_path)
    for _ in range(6):
        _tick(egregore_dir, launches, env)
    assert _launch_count(launches) == 3
    log = (egregore_dir / "watchdog.log").read_text()
    assert "without manifest progress" in log
    assert str(egregore_dir / "relaunch-state") in log


def test_a_session_that_only_bumps_session_count_is_still_a_stall(
    tmp_path: Path,
) -> None:
    """The orchestrator increments session_count first thing every session.

    Fingerprinting the whole manifest read that bump as progress, so the
    cap reset on every relaunch and never fired.
    """
    egregore_dir, launches, env = _setup(tmp_path)
    manifest = egregore_dir / "manifest.json"
    bump = (
        f"jq '.session_count = ((.session_count // 0) + 1)' '{manifest}' "
        f"> '{manifest}.new' && mv '{manifest}.new' '{manifest}'\n"
    )
    stub = tmp_path / "bin" / "claude"
    stub.write_text(stub.read_text() + bump)
    for _ in range(6):
        _tick(egregore_dir, launches, env)
    assert _launch_count(launches) == 3
    assert json.loads(manifest.read_text())["session_count"] == 3


def test_a_manifest_change_resets_the_relaunch_cap(tmp_path: Path) -> None:
    egregore_dir, launches, env = _setup(tmp_path)
    for _ in range(4):
        _tick(egregore_dir, launches, env)
    (egregore_dir / "manifest.json").write_text(
        json.dumps(
            {"work_items": [{"id": "wrk_001", "status": "active", "pipeline_step": 2}]}
        )
    )
    _tick(egregore_dir, launches, env)
    assert _launch_count(launches) == 4


def test_a_session_that_ended_on_a_usage_limit_is_not_a_stall(tmp_path: Path) -> None:
    """A rate-limited session writes budget.json, not the manifest, and
    three of them parked the watchdog for good.
    """
    egregore_dir, launches, env = _setup(tmp_path)
    for _ in range(3):
        _tick(egregore_dir, launches, env)
    (egregore_dir / "budget.json").write_text(
        json.dumps({"cooldown_until": "2000-01-01T00:00:00+00:00"})
    )
    _tick(egregore_dir, launches, env)
    assert _launch_count(launches) == 4


@pytest.mark.parametrize(
    ("denials", "said"),
    [
        (["Write", "Bash", "Write"], "the last one was refused: Bash, Write"),
        ([], None),
    ],
)
def test_the_stop_names_the_tools_the_last_session_was_refused(
    tmp_path: Path, denials: list[str], said: str | None
) -> None:
    """A refused session exits 0 and reports success (measured 2026-12-27).

    It leaves the manifest alone, so the cap stops it, and the stop said
    only that nothing had moved. The reason was in the JSON result above it.
    """
    egregore_dir, launches, env = _setup(tmp_path)
    result = json.dumps(
        {
            "subtype": "success",
            "is_error": False,
            "result": 'I could not write. "permission_denials" explains it.',
            "permission_denials": [{"tool_name": name} for name in denials],
        }
    )
    stub = tmp_path / "bin" / "claude"
    stub.write_text(f"{stub.read_text()}cat <<'JSON'\n{result}\nJSON\n")

    for _ in range(4):
        _tick(egregore_dir, launches, env)

    stop = [
        line
        for line in (egregore_dir / "watchdog.log").read_text().splitlines()
        if "Not relaunching" in line
    ]
    assert len(stop) == 1
    assert (said in stop[0]) if said else ("refused" not in stop[0])


def test_an_earlier_sessions_refusal_is_not_blamed_on_the_last_one(
    tmp_path: Path,
) -> None:
    """The log only grows, and a session that crashes prints no result."""
    egregore_dir, launches, env = _setup(tmp_path)
    stub = tmp_path / "bin" / "claude"
    refusal = json.dumps({"permission_denials": [{"tool_name": "Write"}]})
    stub.write_text(
        f"{stub.read_text()}[ \"$(wc -l < '{launches}')\" -eq 1 ] && "
        f"printf '%s\\n' '{refusal}'\nexit 1\n"
    )

    for _ in range(4):
        _tick(egregore_dir, launches, env)

    log = (egregore_dir / "watchdog.log").read_text()
    assert '"tool_name": "Write"' in log
    assert "Not relaunching" in log
    assert "was refused" not in log
