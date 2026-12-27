"""No tracked file carries a character nobody can see, or a real home path.

Slop auditing reads prose. A hidden character in a hook, a manifest or a
workflow is the same attack in a file that audit never opens.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
PATTERNS = REPO_ROOT / "plugins/scribe/data/languages/en.yaml"

#: Stand-ins the docs and fixtures use for a home directory.
PLACEHOLDER_USERS = {"YOUR_USERNAME", "a", "alice", "dev", "me", "u", "user"}
HOME = re.compile(r"/home/([A-Za-z][\w.-]*)")


def _hidden() -> re.Pattern[str]:
    """Return the audit's own rule, so the two cannot disagree."""
    rules = yaml.safe_load(PATTERNS.read_text(encoding="utf-8"))["tier5"]
    return re.compile("|".join(rules["invisible_unicode"]["patterns"]))


def _tracked_text() -> list[tuple[str, str]]:
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO_ROOT, capture_output=True, check=True
    )
    found = []
    for name in filter(None, listed.stdout.decode().split("\0")):
        path = REPO_ROOT / name
        if path.is_file():
            data = path.read_bytes()
            if b"\0" not in data[:8192]:
                found.append((name, data.decode("utf-8", errors="replace")))
    return found


TEXTS = _tracked_text()


@pytest.mark.parametrize("mark", ["\u200b", "\u202e", "\U000e0041", "x\ufeff"])
def test_the_rule_sees_each_kind_of_hidden_character(mark: str) -> None:
    assert _hidden().search(f"a{mark}b")


def test_no_tracked_file_hides_a_character() -> None:
    hidden = _hidden()
    hits = [
        f"{name}:{text.count(chr(10), 0, match.start()) + 1} U+{ord(match.group()):04X}"
        for name, text in TEXTS
        for match in hidden.finditer(text)
    ]
    assert not hits, hits


def test_no_tracked_file_names_a_real_home_directory() -> None:
    hits = [
        f"{name}: {match.group()}"
        for name, text in TEXTS
        for match in HOME.finditer(text)
        if match.group(1) not in PLACEHOLDER_USERS
    ]
    assert not hits, hits
