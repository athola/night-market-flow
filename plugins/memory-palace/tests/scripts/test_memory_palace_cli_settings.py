"""Feature: enable and disable leave the user's Claude settings as they were."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from scripts.memory_palace_cli import MemoryPalaceCLI

USER_SETTINGS = {
    "model": "example",
    "permissions": {"allow": ["Read(x)"], "deny": ["Bash(rm*)"]},
}


@pytest.fixture
def cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> MemoryPalaceCLI:
    """Return a CLI whose home and settings file are under ``tmp_path``."""
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    instance = MemoryPalaceCLI()
    instance.claude_config = tmp_path / ".claude" / "settings.json"
    instance.claude_config.parent.mkdir()
    instance.claude_config.write_text(json.dumps(USER_SETTINGS), encoding="utf-8")
    return instance


def test_disable_undoes_enable(cli: MemoryPalaceCLI) -> None:
    """Given enable then disable, then no grant outlives the plugin."""
    cli.enable_plugin()
    cli.disable_plugin()

    assert json.loads(cli.claude_config.read_text(encoding="utf-8")) == USER_SETTINGS


def test_enable_grants_only_paths_inside_the_plugin(cli: MemoryPalaceCLI) -> None:
    """``Bash(find*)`` also allows ``find / -delete``, in every project."""
    cli.enable_plugin()

    allow = json.loads(cli.claude_config.read_text(encoding="utf-8"))["permissions"][
        "allow"
    ]
    added = [grant for grant in allow if grant != "Read(x)"]
    assert added
    assert [grant for grant in added if str(cli.plugin_dir) not in grant] == []


def test_every_script_granted_exists(cli: MemoryPalaceCLI) -> None:
    """A grant for a file that is not shipped approves whatever lands there."""
    cli.enable_plugin()

    allow = json.loads(cli.claude_config.read_text(encoding="utf-8"))["permissions"][
        "allow"
    ]
    scripts = [
        grant.removeprefix("Bash(").removesuffix("*)")
        for grant in allow
        if grant.startswith("Bash(") and str(cli.plugin_dir) in grant
    ]
    assert scripts
    assert [path for path in scripts if not Path(path).is_file()] == []


@pytest.mark.parametrize("command", ["enable_plugin", "disable_plugin"])
def test_a_failed_write_leaves_the_settings_whole(
    cli: MemoryPalaceCLI, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    """Given a disk that fails at the last step, then the old bytes remain."""
    before = cli.claude_config.read_bytes()

    def fail(*_args: object, **_kwargs: object) -> None:
        raise OSError("No space left on device")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError, match="No space left"):
        getattr(cli, command)()

    assert cli.claude_config.read_bytes() == before


def test_a_symlinked_settings_file_stays_a_symlink(
    cli: MemoryPalaceCLI, tmp_path: Path
) -> None:
    """Dotfile managers link the file, and a rename would replace the link."""
    managed = tmp_path / "dotfiles.json"
    cli.claude_config.replace(managed)
    cli.claude_config.symlink_to(managed)

    cli.enable_plugin()

    assert cli.claude_config.is_symlink()
    assert str(cli.plugin_dir) in managed.read_text(encoding="utf-8")


def test_disable_names_broad_grants_it_leaves(
    cli: MemoryPalaceCLI, capsys: pytest.CaptureFixture[str]
) -> None:
    """Earlier versions added these, but the user may rely on them now."""
    settings = {"permissions": {"allow": ["Bash(find*)", "Bash(mkdir*)"]}}
    cli.claude_config.write_text(json.dumps(settings), encoding="utf-8")

    cli.disable_plugin()

    assert json.loads(cli.claude_config.read_text(encoding="utf-8")) == settings
    printed = capsys.readouterr().out
    assert "Bash(find*)" in printed
    assert "Bash(mkdir*)" in printed
