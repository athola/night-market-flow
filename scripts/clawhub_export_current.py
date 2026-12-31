#!/usr/bin/env python3
"""Exit 0 when a ClawHub export matches the plugin versions in this checkout.

The publish scripts rebuild the export on any other exit status.

Usage:
    python3 scripts/clawhub_export_current.py <export-dir> <repo-root>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def export_is_current(export_dir: Path, repo_root: Path) -> bool:
    """Return True when every exported skill carries its plugin's version."""
    try:
        manifest = json.loads((export_dir / "manifest.json").read_text())
    except FileNotFoundError:
        return False
    for skill in manifest.get("skills", []):
        # An entry without a source names no plugin to compare against.
        if "source" not in skill:
            continue
        plugin = skill["source"].split(":", 1)[0]
        plugin_json = repo_root / "plugins" / plugin / ".claude-plugin" / "plugin.json"
        if not plugin_json.is_file():
            return False
        if json.loads(plugin_json.read_text()).get("version") != skill.get("version"):
            return False
    return True


if __name__ == "__main__":
    sys.exit(0 if export_is_current(Path(sys.argv[1]), Path(sys.argv[2])) else 1)
