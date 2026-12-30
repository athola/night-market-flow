#!/usr/bin/env python3
"""Print the source files one week's mutation run covers, comma-separated.

A plugin holds more mutants than a CI job can test: sanctum has about 5,000,
and each runs the plugin's suite. The files are dealt into slices, one a
week, so every file is reached once in ``SLICES`` weeks.

Usage: mutation_slice.py PLUGIN_DIR [--week N]
"""

from __future__ import annotations

import argparse
import datetime
from pathlib import Path

SLICES = 24


def sources(plugin: Path) -> list[str]:
    """Return the plugin's own Python files under ``scripts`` and ``src``."""
    return sorted(
        path.relative_to(plugin).as_posix()
        for folder in ("scripts", "src")
        for path in (plugin / folder).rglob("*.py")
        if "__pycache__" not in path.parts
        and not path.name.startswith(("_vendored_", "__init__"))
    )


def pick(files: list[str], week: int) -> list[str]:
    """Return the files for ``week``, which is never empty when files exist."""
    slices = min(SLICES, len(files))
    return files[week % slices :: slices] if slices else []


def _weeks_since_epoch() -> int:
    # Not the ISO week: it restarts each year and would skip slices.
    return datetime.datetime.now(datetime.timezone.utc).date().toordinal() // 7


def main() -> None:
    """Print the slice."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plugin", type=Path)
    parser.add_argument("--week", type=int, default=_weeks_since_epoch())
    args = parser.parse_args()
    if not args.plugin.is_dir():
        parser.error(f"not a directory: {args.plugin}")
    print(",".join(pick(sources(args.plugin), args.week)))


if __name__ == "__main__":
    main()
