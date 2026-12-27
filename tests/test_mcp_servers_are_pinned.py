"""An MCP server started by ``uvx`` is code run at every session start.

Without a version, each start takes whatever PyPI serves that day.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PIN = re.compile(r"^[\w.-]+==\S+$")


def _servers() -> dict[str, dict]:
    return json.loads((REPO_ROOT / ".mcp.json").read_text())["mcpServers"]


def test_every_uvx_server_names_its_version() -> None:
    loose = [
        name
        for name, server in _servers().items()
        if server.get("command") == "uvx" and not PIN.match(server["args"][0])
    ]
    assert not loose


def test_the_install_snippets_give_the_pin_this_repository_runs() -> None:
    pinned = _servers()["markitdown"]["args"][0]
    skill = REPO_ROOT / "plugins/leyline/skills/document-conversion"
    given = [
        arg
        for doc in sorted(skill.rglob("*.md"))
        for arg in re.findall(r'"args":\s*\["(markitdown-mcp[^"]*)"', doc.read_text())
    ]
    assert given
    assert set(given) == {pinned}
