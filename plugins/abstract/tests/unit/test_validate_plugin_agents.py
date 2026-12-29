"""The validator performs the agent checks plugin-validator.md promises.

The agent's instructions list a ``memory`` check and a ``Bash(*)`` check, and
the agent runs ``validate_plugin.py`` and reports what it prints. The script
made neither check, so on 2026-12-28 the agent missed a bad ``memory`` value
in three of the plugins planted with one.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.validate_plugin import PluginValidator


def _plugin(tmp_path: Path, frontmatter: str, *, listed: bool = True) -> Path:
    manifest = {"name": "toolbox", "version": "1.0.0", "description": "d"}
    if listed:
        manifest["agents"] = ["./agents/helper.md"]
    (tmp_path / ".claude-plugin").mkdir()
    (tmp_path / ".claude-plugin/plugin.json").write_text(json.dumps(manifest))
    (tmp_path / "agents").mkdir()
    (tmp_path / "agents/helper.md").write_text(f"---\n{frontmatter}\n---\n\n# H\n")
    return tmp_path


def _warnings(root: Path) -> list[str]:
    validator = PluginValidator(root)
    validator.validate()
    return [w for w in validator.issues["warnings"] if "helper" in w]


@pytest.mark.parametrize("listed", [True, False])
def test_unknown_memory_scope_is_a_warning(tmp_path, listed) -> None:
    root = _plugin(tmp_path, "name: helper\nmemory: global", listed=listed)
    (warning,) = _warnings(root)
    assert "'global'" in warning
    assert "user, project or local" in warning


@pytest.mark.parametrize("scope", ["user", "project", "local", '"project"  # why'])
def test_documented_memory_scopes_pass(tmp_path, scope) -> None:
    assert _warnings(_plugin(tmp_path, f"name: helper\nmemory: {scope}")) == []


@pytest.mark.parametrize(
    "tools",
    ["tools: [Read, Bash(*)]", "tools: Read, Bash(*)", "tools:\n  - Read\n  - Bash(*)"],
)
def test_bash_star_is_flagged_as_plain_bash(tmp_path, tools) -> None:
    (warning,) = _warnings(_plugin(tmp_path, f"name: helper\n{tools}"))
    assert "Bash(*)" in warning


def test_scoped_wildcards_and_body_text_are_left_alone(tmp_path) -> None:
    root = _plugin(tmp_path, "name: helper\ntools: [Bash(npm *), Bash(git * main)]")
    agent = root / "agents/helper.md"
    agent.write_text(agent.read_text() + "\nmemory: global\nBash(*)\n")
    assert _warnings(root) == []


def test_a_skill_granting_bash_star_is_flagged(tmp_path) -> None:
    root = _plugin(tmp_path, "name: helper")
    skill = root / "skills/alpha"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: alpha\ndescription: d\nallowed-tools: Bash(*)\n---\n\n# A\n"
    )
    manifest = json.loads((root / ".claude-plugin/plugin.json").read_text())
    manifest["skills"] = ["./skills/alpha"]
    (root / ".claude-plugin/plugin.json").write_text(json.dumps(manifest))
    validator = PluginValidator(root)
    validator.validate()
    assert any("alpha" in w and "Bash(*)" in w for w in validator.issues["warnings"])
