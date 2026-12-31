"""A plugin installed with its dependencies holds every skill it routes to."""

from __future__ import annotations

import json
import re
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent


def _declared(plugin: Path) -> list[str]:
    manifest = json.loads((plugin / ".claude-plugin" / "plugin.json").read_text())
    return manifest.get("dependencies", [])


def test_every_routed_plugin_is_installed_with_egregore() -> None:
    routed: set[str] = set()
    for table in ("agents/orchestrator.md", "skills/summon-playbook/SKILL.md"):
        for line in (PLUGIN / table).read_text().splitlines():
            if line.startswith("|"):
                routed.update(re.findall(r"Skill\(([\w-]+):", line))

    installed = {"egregore"}
    pending = [PLUGIN]
    while pending:
        for name in _declared(pending.pop()):
            if name not in installed:
                installed.add(name)
                pending.append(PLUGIN.parent / name)

    assert routed - installed == set()
