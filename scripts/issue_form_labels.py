#!/usr/bin/env python3
"""Print the labels that a task form's answers name, as GitHub's API takes them.

GitHub writes a form's answers into the issue body as ``### Field`` sections.
The body arrives in ``ISSUE_BODY``. Anyone can write it, so only an answer the
form offers becomes a label. Prints nothing when no answer matches.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

PLUGINS = Path(__file__).resolve().parent.parent / "plugins"
TYPES = ("bugfix", "feature", "refactor", "docs", "test", "research")
LEVELS = {
    "Priority": {level: f"{level}-priority" for level in ("high", "medium", "low")},
    "Effort": {
        "small (under 2 hours)": "small-effort",
        "medium (2 to 8 hours)": "medium-effort",
        "large (over a day)": "large-effort",
    },
}


def labels(body: str) -> list[str]:
    """Return the labels named by the answers in *body*."""
    offered = {
        "Type": {name: name for name in TYPES},
        "Plugin": {
            manifest.parent.parent.name: f"plugin:{manifest.parent.parent.name}"
            for manifest in PLUGINS.glob("*/.claude-plugin/plugin.json")
        },
        **LEVELS,
    }
    sections = re.split(r"^### +(.+?) *$", body.replace("\r\n", "\n"), flags=re.M)
    found = {
        offered[field][answer.strip()]
        for field, text in zip(sections[1::2], sections[2::2])
        if field in offered
        for answer in text.split(",")
        if answer.strip() in offered[field]
    }
    return sorted(found)


if __name__ == "__main__":
    if names := labels(os.environ.get("ISSUE_BODY", "")):
        print(json.dumps({"labels": names}))
