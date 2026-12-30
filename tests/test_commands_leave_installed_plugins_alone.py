"""Commands run from an install do not build an environment inside it.

``uv run --project <plugin>`` writes a ``.venv`` into the plugin folder,
test tools included: 34 packages for memory-palace. ``--with-editable``
builds the same dependencies in uv's cache.
"""

from __future__ import annotations

import re
from pathlib import Path

PLUGINS = Path(__file__).resolve().parents[1] / "plugins"
IN_PLUGIN = re.compile(
    r"uv (?:run|sync)[^\n`]*--(?:project|directory)[ =]\"?\$\{?CLAUDE_PLUGIN_ROOT"
)


def test_no_shipped_command_builds_in_the_plugin_folder() -> None:
    shipped = [
        path
        for pattern in ("*.md", "*.js", "*.json", "*.sh")
        for folder in ("agents", "commands", "hooks", "skills", "workflows")
        for path in PLUGINS.glob(f"*/{folder}/**/{pattern}")
    ]
    assert len(shipped) > 500
    found = [
        str(path.relative_to(PLUGINS))
        for path in shipped
        if IN_PLUGIN.search(path.read_text(encoding="utf-8"))
    ]
    assert found == []


def test_the_pattern_matches_the_form_it_forbids() -> None:
    assert IN_PLUGIN.search('uv run --project "${CLAUDE_PLUGIN_ROOT}" python x.py')
    assert not IN_PLUGIN.search(
        'uv run --no-project --with-editable "${CLAUDE_PLUGIN_ROOT}" python x.py'
    )
