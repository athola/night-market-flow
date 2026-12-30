"""A hookify catalog rule must not drift from its canonical rule.

`.claude/rules/*.md` is where a rule is decided. Some of those rules are
also published through hookify's rule catalog, condensed, for use in other
repositories. The two copies are deliberately different lengths, so a
byte-comparison would be wrong.

The catalog copy carries the hookify settings: the rule name, the event it
fires on, the action, and the regex that triggers it. The canonical file
carries none of them. Claude Code reads only ``paths`` from a rule file, so
settings there were text that did nothing, and keeping them equal in both
places made the canonical file look like the one hookify loads.
"""

from __future__ import annotations

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
CANONICAL_DIR = REPO_ROOT / ".claude" / "rules"
CATALOG_DIR = REPO_ROOT / "plugins" / "hookify" / "skills" / "rule-catalog" / "rules"


def _frontmatter(path: Path) -> str:
    """Return the YAML frontmatter block, without its delimiters."""
    text = path.read_text()
    if not text.startswith("---\n"):
        return ""
    end = text.find("\n---\n", 4)
    return text[4:end] if end != -1 else ""


def _keys(path: Path) -> set[str]:
    """Return the top-level keys of the frontmatter."""
    lines = _frontmatter(path).splitlines()
    return {line.split(":")[0] for line in lines if line[:1].isalpha()}


def _mirrored_pairs() -> list[tuple[Path, Path]]:
    """Every catalog rule that shares a filename with a canonical rule."""
    pairs = []
    for catalog in sorted(CATALOG_DIR.rglob("*.md")):
        canonical = CANONICAL_DIR / catalog.name
        if canonical.exists():
            pairs.append((canonical, catalog))
    return pairs


def test_at_least_one_rule_is_mirrored() -> None:
    """The pairing this suite guards has to exist for it to guard anything."""
    assert _mirrored_pairs(), "no catalog rule shares a name with a canonical rule"


@pytest.mark.parametrize(
    ("canonical", "catalog"),
    _mirrored_pairs(),
    ids=lambda p: p.parent.name + "/" + p.name,
)
def test_only_the_catalog_copy_carries_hookify_settings(
    canonical: Path, catalog: Path
) -> None:
    """The settings are in the file hookify installs, and nowhere else."""
    settings = {"name", "enabled", "event", "action", "conditions", "pattern"}
    assert {"name", "enabled", "event", "action"} <= _keys(catalog)
    assert not settings & _keys(canonical)


@pytest.mark.parametrize(
    ("canonical", "catalog"),
    _mirrored_pairs(),
    ids=lambda p: p.parent.name + "/" + p.name,
)
def test_catalog_copy_names_its_canonical_source(
    canonical: Path, catalog: Path
) -> None:
    """A reader of the condensed copy must be able to find the full one."""
    assert canonical.name in catalog.read_text(), (
        f"{catalog.relative_to(REPO_ROOT)} does not name its canonical source"
    )
