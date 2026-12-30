"""Commands run from an install do not build an environment inside it.

``uv run --project <plugin>`` writes a ``.venv`` into the plugin folder,
test tools included: 34 packages for memory-palace. ``--with-editable``
builds the same dependencies in uv's cache.

They do not run code from the project either. ``uv run --no-project``
still starts ``.venv/bin/python`` from the working directory, so a cloned
repository could plant one. ``uv tool run`` ignores it.
"""

from __future__ import annotations

import re
from pathlib import Path

PLUGINS = Path(__file__).resolve().parents[1] / "plugins"
IN_PLUGIN = re.compile(
    r"uv (?:run|sync)[^\n`]*--(?:project|directory)[ =]\"?\$\{?CLAUDE_PLUGIN_ROOT"
)


FROM_PROJECT = re.compile(r"uv run[^\n`]*--no-project")


def _shipped(pattern: re.Pattern[str]) -> list[str]:
    """Return the shipped files whose text matches ``pattern``."""
    shipped = [
        path
        for glob in ("*.md", "*.js", "*.json", "*.sh", "*.py")
        for folder in ("agents", "commands", "hooks", "skills", "workflows")
        for path in PLUGINS.glob(f"*/{folder}/**/{glob}")
    ]
    assert len(shipped) > 500
    return [
        str(path.relative_to(PLUGINS))
        for path in shipped
        if pattern.search(path.read_text(encoding="utf-8"))
    ]


def test_no_shipped_command_builds_in_the_plugin_folder() -> None:
    assert _shipped(IN_PLUGIN) == []


def test_no_shipped_command_can_start_the_projects_python() -> None:
    assert _shipped(FROM_PROJECT) == []


def test_the_pattern_matches_the_form_it_forbids() -> None:
    assert IN_PLUGIN.search('uv run --project "${CLAUDE_PLUGIN_ROOT}" python x.py')
    assert not IN_PLUGIN.search(
        'uv tool run --with-editable "${CLAUDE_PLUGIN_ROOT}" python x.py'
    )
    assert FROM_PROJECT.search("uv run --no-project --with pyyaml python x.py")
    assert FROM_PROJECT.search("uv run --with pyyaml --no-project python x.py")
