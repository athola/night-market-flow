"""Keep the capture files and the capture index telling one story.

The index drain decides what to keep, but the decision stayed in the
index while each file went on saying ``pending_review``. And a file the
index had lost was invisible to the drain: parallel fetches overwrote
each other's entries, which left 97 of 400 captures on one machine with
no entry at all.
"""

from __future__ import annotations

import contextlib
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from memory_palace._vendored_leyline_atomic_file import file_lock
from memory_palace.capture_status import (
    ARCHIVED,
    CAPTURE_PREFIXES,
    TRIAGED,
    needs_review,
    set_status,
)
from memory_palace.corpus._frontmatter import split_entry
from memory_palace.corpus.index_analytics import INERT_ROUTING_TYPE, _parse_timestamp
from memory_palace.corpus.index_promoter import (
    ARCHIVED_ROUTING_TYPE,
    _backup_and_load,
    _write_index_atomic,
)

#: Who ``reviewed_by`` names when a rule made the decision.
DRAIN = "index-drain"


@dataclass
class Adoption:
    """Index rows for captures the index lost, and copies a newer one replaced."""

    entries: dict[str, dict[str, Any]] = field(default_factory=dict)
    superseded: list[Path] = field(default_factory=list)


def find_captures(root: Path) -> list[Path]:
    """Return the files the capture hooks wrote, by name."""
    staging = root / "data" / "staging"
    return sorted(
        path for prefix in CAPTURE_PREFIXES for path in staging.glob(f"{prefix}*.md")
    )


def record_triage(index: dict[str, Any], root: Path) -> dict[str, int]:
    """Write each drained entry's outcome into its capture file.

    Only an undecided capture inside the queue is touched, so a person's
    decision stands and an index row cannot name a file elsewhere.
    Returns how many files got each status.
    """
    captures = {path.resolve(): path for path in find_captures(root)}
    counts: Counter[str] = Counter()
    for entry in index.get("entries", {}).values():
        routing = entry.get("routing_type", INERT_ROUTING_TYPE)
        path = captures.get((root / str(entry.get("stored_at", ""))).resolve())
        if path is None or routing == INERT_ROUTING_TYPE:
            continue
        status = ARCHIVED if routing == ARCHIVED_ROUTING_TYPE else TRIAGED
        # A capture hook in another session may prune the file meanwhile.
        with contextlib.suppress(FileNotFoundError):
            if needs_review(path) and set_status(path, status, by=DRAIN):
                counts[status] += 1
    return dict(counts)


def _page_text(body: str) -> str:
    """Return the fetched text without the headings the hook wrote around it."""
    _, marker, rest = body.partition("</summary>\n\n")
    return rest.rpartition("\n\n</details>")[0] if marker else body


def propose_adoptions(
    index: dict[str, Any],
    root: Path,
    *,
    url_key: Callable[[str], str],
    null_reason: Callable[[str], str | None],
) -> Adoption:
    """Build index rows for undecided captures no entry points at.

    Pure: the index is not changed. When one page was captured twice, the
    newest capture gets the entry and the older file is ``superseded``.

    Args:
        index: A loaded capture index.
        root: The directory that contains ``data/``.
        url_key: The capture hook's key function, so its lookups find the row.
        null_reason: Says why a page's text holds nothing usable, if so.

    """
    entries = dict(index.get("entries", {}))
    indexed = {str(entry.get("stored_at")) for entry in entries.values()}
    lost: list[tuple[Any, Path, dict[str, Any]]] = []
    for path in find_captures(root):
        stored_at = path.relative_to(root).as_posix()
        if stored_at in indexed or not needs_review(path):
            continue
        meta, body = split_entry(path.read_text(encoding="utf-8"))
        if not meta or not meta.get("url") or not meta.get("content_hash"):
            continue
        captured = _parse_timestamp(str(meta.get("created_at")))
        entry = {
            "content_hash": str(meta["content_hash"]),
            "stored_at": stored_at,
            "importance_score": 50,
            "last_updated": captured.isoformat(),
            "title": str(meta.get("topic") or meta["url"]),
            "maturity": "seedling",
            "routing_type": INERT_ROUTING_TYPE,
            "url": str(meta["url"]),
        }
        reason = null_reason(_page_text(body))
        if reason:
            entry["null_capture"] = reason
        lost.append((captured, path, entry))

    found = Adoption()
    for captured, path, entry in sorted(lost, key=lambda item: item[:2]):
        key = url_key(entry["url"])
        # Entries written before 1.10.1 were keyed in lowercase.
        current = entries.get(key) or entries.get(key.lower())
        if current:
            other = root / str(current.get("stored_at", ""))
            if other.is_file():
                if _parse_timestamp(current.get("last_updated")) >= captured:
                    found.superseded.append(path)
                    continue
                found.superseded.append(other)
        entries[key] = found.entries[key] = entry
    return found


def adopt_captures(
    index_path: Path,
    root: Path,
    *,
    backup_dir: Path,
    url_key: Callable[[str], str],
    null_reason: Callable[[str], str | None],
) -> Adoption:
    """Back up the index, add the captures it lost, and archive older copies.

    Reads the index again under the capture hook's lock, so a capture
    indexed since a dry run is kept. Does nothing, backup included, when
    no capture is missing.
    """
    backup_dir.mkdir(parents=True, exist_ok=True)
    with file_lock(index_path):
        backup, index = _backup_and_load(
            index_path, backup_dir, "memory-palace-index-adopt-{}.yaml"
        )
        found = propose_adoptions(index, root, url_key=url_key, null_reason=null_reason)
        if found.entries:
            entries = index.setdefault("entries", {})
            hashes = index.setdefault("hashes", {})
            for key, entry in found.entries.items():
                entries.pop(key.lower(), None)
                entries[key] = entry
                hashes.setdefault(entry["content_hash"], entry["stored_at"])
            _write_index_atomic(index, index_path)
        else:
            backup.unlink(missing_ok=True)
    for path in found.superseded:
        if needs_review(path):
            set_status(path, ARCHIVED, by=DRAIN)
    return found
