"""What the palace CLI must leave alone, and what its exit status must say."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
from scripts.memory_palace_cli import MemoryPalaceCLI

from memory_palace.palace_manager import MemoryPalaceManager

from .conftest import _default_tending_opts

CLI = Path(__file__).resolve().parents[2] / "scripts" / "memory_palace_cli.py"
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _run_cli(tmp_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(tmp_path / "home"),
        "PALACES_DIR": str(tmp_path / "palaces"),
        "MEMORY_PALACE_DATA_DIR": str(tmp_path / "data-root"),
    }
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


def _aged_palace(tmp_path: Path, age_days: int) -> Path:
    manager = MemoryPalaceManager(
        str(tmp_path / "settings.json"), str(tmp_path / "palaces")
    )
    palace = manager.create_palace("p", "d")
    path = tmp_path / "palaces" / f"{palace['id']}.json"
    data = json.loads(path.read_text())
    stamp = datetime.now(timezone.utc) - timedelta(days=age_days)
    data["associations"] = {
        "entry": {"timestamp": stamp.isoformat(), "novelty_score": 0.9}
    }
    path.write_text(json.dumps(data))
    return path


class TestPruneApplyThreshold:
    """``prune --apply`` deletes by the threshold the user previewed."""

    def test_entry_younger_than_stale_days_is_not_deleted(self, tmp_path: Path) -> None:
        """The flag was once ignored, and a fixed limit deleted this entry."""
        path = _aged_palace(tmp_path, age_days=100)

        result = _run_cli(tmp_path, "prune", "--stale-days", "365", "--apply")

        assert result.returncode == 0, result.stdout + result.stderr
        assert list(json.loads(path.read_text())["associations"]) == ["entry"]

    def test_entry_older_than_stale_days_is_deleted(self, tmp_path: Path) -> None:
        """The counterpart: honoring the flag must not disable pruning."""
        path = _aged_palace(tmp_path, age_days=100)

        _run_cli(tmp_path, "prune", "--stale-days", "30", "--apply")

        assert json.loads(path.read_text())["associations"] == {}


def _garden(tmp_path: Path, plots: list[dict]) -> Path:
    path = tmp_path / "garden.json"
    path.write_text(json.dumps({"garden": {"plots": plots}}))
    return path


class TestTendingActsOnPlotsNotNames:
    """Plots that share a name are tended one by one."""

    @pytest.mark.parametrize("names", [{"name": "x"}, {}], ids=["same", "unnamed"])
    def test_fresh_namesake_of_an_old_plot_stays(
        self, tmp_path: Path, names: dict
    ) -> None:
        """Plots are matched by id, because names repeat within a garden."""
        old = (NOW - timedelta(days=400)).isoformat()
        garden = _garden(
            tmp_path,
            [
                {**names, "id": "old", "last_tended": old},
                {**names, "id": "fresh", "last_tended": NOW.isoformat()},
            ],
        )

        MemoryPalaceCLI().garden_tend(
            _default_tending_opts(path=str(garden), now=NOW.isoformat(), apply=True)
        )

        after = json.loads(garden.read_text())["garden"]
        assert [p["id"] for p in after["plots"]] == ["fresh"]
        assert [p["id"] for p in after["compost"]] == ["old"]


class TestTendingPrometheus:
    """``garden tend --prometheus`` emits one count per action."""

    def test_counts_are_printed_with_the_label(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Dashboards select on the label, and each plot is counted once."""
        old = (NOW - timedelta(days=400)).isoformat()
        garden = _garden(tmp_path, [{"name": "a", "last_tended": old}, {"name": "b"}])

        MemoryPalaceCLI().garden_tend(
            _default_tending_opts(
                path=str(garden), now=NOW.isoformat(), prometheus=True, label="g1"
            )
        )

        out = capsys.readouterr().out
        assert 'garden_tending_actions{garden="g1",action="archive"} 1' in out
        assert 'garden_tending_actions{garden="g1",action="prune"} 1' in out
        assert 'garden_tending_actions{garden="g1",action="stale"} 0' in out


class TestInstallTarget:
    """``install`` writes under ``~/.claude/skills`` and nowhere else."""

    def test_another_plugins_cached_skills_are_left_alone(self, tmp_path: Path) -> None:
        """The plugin cache belongs to every plugin, so a shared name is no claim."""
        cached = tmp_path / ".claude/plugins/cache/m/other/1.0/skills/memory-palace"
        cached.mkdir(parents=True)
        (cached / "SKILL.md").write_text("theirs")

        with patch.object(Path, "home", return_value=tmp_path):
            assert MemoryPalaceCLI().install_skills() is False

        assert (cached / "SKILL.md").read_text() == "theirs"
        assert [p.name for p in cached.iterdir()] == ["SKILL.md"]


class TestExitStatusAndPaths:
    """Exit status and paths."""

    def test_unsupported_manager_command_exits_nonzero(self, tmp_path: Path) -> None:
        """A script calling this must be able to tell that nothing ran."""
        result = _run_cli(tmp_path, "manager", "list")

        assert result.returncode == 1
        assert "not supported" in result.stdout

    def test_enable_creates_the_directory_palaces_are_read_from(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """`PALACES_DIR` moves the store, and setup has to follow it."""
        cli = MemoryPalaceCLI()
        cli.claude_config = tmp_path / ".claude" / "settings.json"
        cli.config_file = tmp_path / "absent.json"
        palaces = tmp_path / "palaces"

        with (
            patch.object(Path, "home", return_value=tmp_path),
            patch.dict("os.environ", {"PALACES_DIR": str(palaces)}),
        ):
            cli.enable_plugin()

        assert f"Palace storage directory: {palaces}" in capsys.readouterr().out
        assert palaces.is_dir()
        assert not (tmp_path / "memory-palaces").exists()
