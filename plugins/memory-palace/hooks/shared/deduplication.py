"""Deduplication and index management for memory-palace.

Uses fast hashing and in-memory caching for performance.
Implements atomic writes for data integrity.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING

yaml: ModuleType | None
try:
    import yaml
except ImportError:
    yaml = None

if TYPE_CHECKING:
    from collections.abc import Iterator
    from typing import Any


# update_index reloads and rewrites the whole index under a 3 s lock, and a
# capture that waits longer is dropped. On a 1443-entry index a cycle took
# about 1.2 s of CPU in pure-Python YAML, 0.25 s with libyaml and 0.02 s as
# JSON. Callers reach these only once yaml imported.

# Written as \uXXXX, which JSON and YAML read alike. As they are, YAML folds
# U+2028 and rejects U+FFFE. Above U+FFFF the two escapes differ and the plain
# character is safe in both.
_ESCAPED = re.compile("[\x7f-\uffff]")
# Half of a character pair, as in a title cut mid-emoji. libyaml rejects it.
_SURROGATE = re.compile("[\ud800-\udfff]")
# YAML allows 1024 characters in an inline key, quotes and escapes included.
_MAX_INLINE_KEY = 1000


def _require_yaml() -> Any:
    if yaml is None:
        msg = "PyYAML is required to read or write the capture index"
        raise RuntimeError(msg)
    return yaml


def _parse_index(stream: Any) -> Any:
    yaml = _require_yaml()
    text = stream if isinstance(stream, str) else stream.read()
    if text.startswith("{"):
        # Flow-style YAML opens the same way, and a cut-off file has to
        # surface as the YAMLError the caller sets it aside on.
        with contextlib.suppress(ValueError):
            return json.loads(text)
    if yaml.__with_libyaml__:
        return yaml.load(text, Loader=yaml.CSafeLoader)
    return yaml.safe_load(text)


def _as_json(value: Any, indent: int | None = None) -> str:
    text = json.dumps(value, ensure_ascii=False, indent=indent)
    return _ESCAPED.sub(lambda m: f"\\u{ord(m[0]):04x}", text)


def _keys_suit_json(index: dict[str, Any]) -> bool:
    """Whether every URL, path and hash is text short enough to be inline."""
    return all(
        isinstance(key, str) and len(_as_json(key)) <= _MAX_INLINE_KEY
        for section in index.values()
        if isinstance(section, dict)
        for key in section
    )


def _without_surrogates(value: Any) -> Any:
    if isinstance(value, str):
        return _SURROGATE.sub("\ufffd", value)
    if isinstance(value, dict):
        return {
            _without_surrogates(key): _without_surrogates(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_without_surrogates(item) for item in value]
    return value


def _dump_index(index: dict[str, Any]) -> str:
    """Return the index as JSON that is also YAML, or as YAML where they differ."""
    yaml = _require_yaml()
    index = _without_surrogates(index)
    if _keys_suit_json(index):
        # A date in a hand-edited file raises TypeError.
        with contextlib.suppress(TypeError):
            return _as_json(index, indent=1) + "\n"
    dumper = yaml.CSafeDumper if yaml.__with_libyaml__ else yaml.SafeDumper
    text: str = yaml.dump(
        index, Dumper=dumper, default_flow_style=False, sort_keys=False
    )
    return text


# hooks/shared/ -> the plugin root's src/. Hooks already put this on the
# path, but this module is imported directly by tests and by scripts
# that never ran a hook, so it cannot rely on that.
_SRC = str(Path(__file__).resolve().parents[2] / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from memory_palace._vendored_leyline_atomic_file import file_lock, write_atomic
from memory_palace.paths import persistent_root as _persistent_root

# Try to use xxhash for speed, fall back to hashlib
try:
    import xxhash

    _USE_XXHASH = True
except ImportError:
    _USE_XXHASH = False

# Index cache
_index_cache: dict[str, Any] | None = None
_index_mtime: float = 0
# True while the cached index substitutes for a file that failed to parse.
# update_index reads it to set that file aside before writing.
_index_load_failed = False
_warned_no_yaml = False


def _get_index_path() -> Path:
    """Get path to the capture index.

    The index accumulates an entry per capture, so it is user data and
    must outlive the version that wrote it. Resolving it from
    ``__file__`` alone made it version scoped: on this machine the
    1.9.17 tree held a 5,467-line index and 1.9.18 started a fresh one,
    each invisible to the other (issue #661).

    The ``hooks/`` segment is kept deliberately. Entries record
    ``stored_at`` relative to the root and a wall of consumers resolve
    the index as ``<root>/hooks/memory-palace-index.yaml``: the
    maintenance CLI, the pre-commit drain gate, the promoter. Because
    ``persistent_root`` is the identity in a source checkout, all of
    them read the same local, gitignored file there (#1067).
    """
    hooks_dir = Path(__file__).resolve().parent.parent
    return _persistent_root(hooks_dir.parent) / "hooks" / "memory-palace-index.yaml"


def get_content_hash(content: str | bytes) -> str:
    """Generate fast hash of content.

    Uses xxhash if available (10x faster), otherwise SHA256.
    """
    if isinstance(content, str):
        content = content.encode("utf-8")

    if _USE_XXHASH:
        return f"xxh:{xxhash.xxh64(content).hexdigest()}"
    return f"sha256:{hashlib.sha256(content).hexdigest()[:16]}"


# `ref` is not tracking: it selects a git ref on GitHub and many doc sites.
_TRACKING_PARAMS = frozenset({"utm_source", "utm_medium", "utm_campaign"})


SEARCH_KEY_PREFIX = "search:"


def get_url_key(url: str) -> str:
    """Normalize URL for consistent keying.

    A ``search:`` key holds a query, not a URL, and is returned as given:
    the normalizer would drop a trailing ``?`` and query-like pairs.
    """
    if url.startswith(SEARCH_KEY_PREFIX):
        return url
    # Fragment first: a trailing slash before "#" is still a trailing slash.
    url = url.split("#", 1)[0]

    # Remove common tracking parameters, rebuilding the query so the
    # first surviving parameter keeps the "?" separator.
    base, has_query, query = url.partition("?")
    if has_query:
        kept = [
            pair
            for pair in query.split("&")
            if pair and pair.split("=", 1)[0] not in _TRACKING_PARAMS
        ]
        url = f"{base}?{'&'.join(kept)}" if kept else base

    # Scheme and host are case-insensitive; a path or query may not be
    # (a video id, a base64 token), so folding it merged distinct pages.
    # A string with no scheme is folded whole, since its host cannot be
    # told apart from its path.
    scheme, sep, rest = url.rstrip("/").partition("://")
    if not sep:
        return scheme.lower()
    host = rest.split("/", 1)[0].split("?", 1)[0]
    return f"{scheme.lower()}://{host.lower()}{rest[len(host) :]}"


def _legacy_url_key(url: str) -> str:
    """Return the key older index entries were stored under.

    Before path and query case were kept, the whole normalized URL was
    lowercased. Lookups try this key too, so existing entries are not
    orphaned and re-captured as duplicates.
    """
    return get_url_key(url).lower()


def _warn_no_yaml_once() -> None:
    """Tell the operator once per process that captures are not persisted."""
    global _warned_no_yaml  # noqa: PLW0603 - once-per-process latch
    if not _warned_no_yaml:
        _warned_no_yaml = True
        print(
            "[memory-palace] WARNING: PyYAML is not installed; dedup "
            "persistence is off and the capture index is neither read nor "
            "written.",
            file=sys.stderr,
        )


def _set_aside_corrupt_index(index_path: Path) -> None:
    """Rename an unparsable index to a timestamped sibling and say where.

    Renaming rather than refusing the write keeps captures persisting,
    and keeps the unreadable bytes for a person to repair or merge.
    """
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = index_path.with_name(f"{index_path.name}.corrupt-{stamp}")
    os.replace(index_path, target)
    print(
        f"[memory-palace] WARNING: moved unparsable index to {target}; "
        f"starting a fresh index at {index_path}.",
        file=sys.stderr,
    )


def _load_index() -> dict[str, Any]:
    """Load index from disk with caching."""
    global _index_cache, _index_mtime, _index_load_failed  # noqa: PLW0603 - module-level cache requires global for mtime-based invalidation

    if yaml is None:
        _warn_no_yaml_once()

    index_path = _get_index_path()

    try:
        current_mtime = index_path.stat().st_mtime

        if _index_cache is not None and current_mtime <= _index_mtime:
            return _index_cache

        if yaml is None:
            _index_cache = {"entries": {}, "hashes": {}}
            return _index_cache

        _index_load_failed = False
        try:
            with open(index_path, encoding="utf-8") as f:
                _index_cache = _parse_index(f) or {
                    "entries": {},
                    "hashes": {},
                }
            if not isinstance(_index_cache, dict):
                # A list parses fine and then raised on `.setdefault`,
                # outside this set-aside path.
                raise yaml.YAMLError("index is not a mapping")
            for section in ("entries", "hashes"):
                # `entries: []` or a bare `entries:` passed the check above,
                # and every caller then raised on `.items()` or `.get()`.
                if not isinstance(_index_cache.get(section, {}), dict):
                    raise yaml.YAMLError(f"index {section} is not a mapping")
        except (yaml.YAMLError, UnicodeDecodeError) as exc:
            # Issue #528: a corrupt index file must not take down web-research
            # store calls. Reads proceed on an empty index and leave the file
            # alone. The next update_index moves the file aside before writing,
            # so the unparsable entries are never overwritten.
            print(
                f"[memory-palace] WARNING: corrupt YAML index at "
                f"{index_path}: {exc}; using an empty index. The next "
                f"capture moves the file to a .corrupt-<timestamp> sibling.",
                file=sys.stderr,
            )
            _index_load_failed = True
            _index_cache = {"entries": {}, "hashes": {}}
            _index_mtime = current_mtime
            return _index_cache

        # validate required keys exist
        _index_cache.setdefault("entries", {})
        _index_cache.setdefault("hashes", {})

        _index_mtime = current_mtime
        return _index_cache

    except FileNotFoundError:
        _index_load_failed = False
        _index_cache = {"entries": {}, "hashes": {}}
        return _index_cache


def is_known(
    content_hash: str | None = None,
    url: str | None = None,
    path: str | None = None,
) -> bool:
    """Fast check if content is already indexed.

    Can check by hash, URL, or path. Returns True if any match.
    """
    index = _load_index()

    if content_hash and content_hash in index.get("hashes", {}):
        return True

    if url:
        entries = index.get("entries", {})
        if get_url_key(url) in entries or _legacy_url_key(url) in entries:
            return True

    if path:
        path_key = str(Path(path).resolve())
        if path_key in index.get("entries", {}):
            return True

    return False


def get_stored_at(content_hash: str) -> str | None:
    """Return the file these bytes are stored in, or None if unseen.

    ``hashes`` is content-addressed: it answers "where does this content
    already live?" so a second URL serving the same bytes can point at
    the existing capture instead of writing a duplicate.
    """
    index = _load_index()
    stored_at = index.get("hashes", {}).get(content_hash)
    return stored_at if isinstance(stored_at, str) else None


def _drop_unreferenced_hash(
    index: dict[str, Any], superseded: str | None, current: str
) -> None:
    """Drop a hash mapping that no surviving entry points at.

    Re-indexing content that changed leaves the previous mapping behind.
    An unreferenced mapping still answers ``is_known`` with True, so it
    suppresses a later capture of content that no entry can retrieve.
    """
    if not superseded or superseded == current:
        return

    still_referenced = any(
        entry.get("content_hash") == superseded
        for entry in index.get("entries", {}).values()
    )
    if not still_referenced:
        index.get("hashes", {}).pop(superseded, None)


def get_entry(url: str | None = None, path: str | None = None) -> dict[str, Any] | None:
    """Get existing entry details for comparison."""
    index = _load_index()

    if url:
        entries = index.get("entries", {})
        entry = entries.get(get_url_key(url)) or entries.get(_legacy_url_key(url))
        return entry if isinstance(entry, dict) else None

    if path:
        path_key = str(Path(path).resolve())
        entry = index.get("entries", {}).get(path_key)
        return entry if isinstance(entry, dict) else None

    return None


def needs_update(
    content_hash: str, url: str | None = None, path: str | None = None
) -> bool:
    """Check if existing entry needs update (content changed)."""
    entry = get_entry(url=url, path=path)

    if not entry:
        return True  # Not indexed yet

    return entry.get("content_hash") != content_hash


def forget_stored(stored_paths: set[str]) -> None:
    """Drop the entries and hashes of capture files that were deleted.

    Pruning a capture file left its entry behind, so ``is_known`` kept
    answering True for content nothing can retrieve, and the page was
    never captured again. Same lock and write-back as ``update_index``.
    """
    global _index_cache, _index_mtime  # noqa: PLW0603 - same module cache update_index refreshes
    if not stored_paths or yaml is None:
        return
    with _index_lock():
        _index_cache = None
        index = _load_index()
        if _index_load_failed:
            # update_index sets a corrupt index aside before writing; a prune
            # has nothing to add, so it leaves the file for that path.
            return
        index["entries"] = {
            key: entry
            for key, entry in index["entries"].items()
            if entry.get("stored_at") not in stored_paths
        }
        index["hashes"] = {
            digest: where
            for digest, where in index["hashes"].items()
            if where not in stored_paths
        }
        index_path = _get_index_path()
        write_atomic(index_path, _dump_index(index))
        _index_cache = index
        _index_mtime = index_path.stat().st_mtime


# Far longer than any hook may run, so no write this old is in progress.
_ABANDONED_AFTER_SECONDS = 3600


def sweep_abandoned_writes() -> None:
    """Remove temporary index files left by hooks killed while writing."""
    index_path = _get_index_path()
    cutoff = time.time() - _ABANDONED_AFTER_SECONDS
    for leftover in index_path.parent.glob(f"{index_path.stem}*.tmp"):
        # A parallel hook may sweep the same file first.
        with contextlib.suppress(OSError):
            if leftover.stat().st_mtime < cutoff:
                leftover.unlink()


def update_index(  # noqa: PLR0913 - index entries have many metadata fields
    content_hash: str,
    stored_at: str,
    importance_score: int,
    *,
    url: str | None = None,
    path: str | None = None,
    title: str | None = None,
    maturity: str | None = None,
    routing_type: str | None = None,
    null_capture: str | None = None,
) -> None:
    """Add or update entry in index.

    Args:
        content_hash: Hash of content for change detection
        stored_at: Path where content was stored
        importance_score: Score from knowledge-intake evaluation (0-100)
        url: Source URL (for web content)
        path: Local path (for local docs)
        title: Content title
        maturity: Knowledge maturity level (seedling, growing, evergreen)
        routing_type: Application routing (local, meta, both)
        null_capture: Reason a 2xx fetch carried no content
            (redirect notice, empty result set). Set by the fetch
            hook. The promoter archives rather than promotes these.

    Note: This does write to disk - use sparingly.

    Raises:
        ValueError: if ``importance_score`` is outside the documented
            closed range [0, 100]. Validation runs before any state
            mutation so a bad score cannot poison the cache or the
            on-disk index.
        TimeoutError: if another process holds the index lock past
            ``_LOCK_TIMEOUT_SECONDS``. Nothing has been written.

    """
    if not 0 <= importance_score <= 100:
        raise ValueError(
            f"importance_score must be in [0, 100], got {importance_score}"
        )

    global _index_cache, _index_mtime, _index_load_failed  # noqa: PLW0603 - invalidate module-level cache after disk write

    with _index_lock():
        # Another process may have written since this one cached the
        # index: reload under the lock so its entries are kept.
        _index_cache = None
        index = _load_index()
        now = datetime.now(timezone.utc).isoformat()

        # The index is content-addressed: one piece of content is stored in one
        # file. When these bytes are already stored, the entry adopts that
        # canonical location instead of overwriting the mapping with a
        # private copy - the write that used to leave an earlier entry
        # pointing at a path `hashes` no longer agreed with.
        stored_at = index["hashes"].setdefault(content_hash, stored_at)

        entry = {
            "content_hash": content_hash,
            "stored_at": stored_at,
            "importance_score": importance_score,
            "last_updated": now,
        }

        if title:
            entry["title"] = title

        # Align with knowledge-intake evaluation schema
        if maturity:
            entry["maturity"] = maturity  # seedling, growing, evergreen
        if routing_type:
            entry["routing_type"] = routing_type  # local, meta, both
        if null_capture:
            entry["null_capture"] = null_capture

        key: str | None = None
        if url:
            key = get_url_key(url)
            entry["url"] = url
        elif path:
            key = str(Path(path).resolve())
            entry["path"] = path

        if key is not None:
            superseded = index["entries"].get(key, {}).get("content_hash")
            if url:
                # An entry kept under the legacy lowercase key moves to the new
                # key, so the write leaves no orphan twin behind.
                legacy = index["entries"].pop(_legacy_url_key(url), None)
                if legacy is not None and key != _legacy_url_key(url):
                    superseded = superseded or legacy.get("content_hash")
            index["entries"][key] = entry
            _drop_unreferenced_hash(index, superseded, content_hash)

        # Atomic write back using tempfile + rename
        if yaml is None:
            # Cannot persist without yaml - cache only
            _warn_no_yaml_once()
            _index_cache = index
            return

        index_path = _get_index_path()
        if _index_load_failed:
            _set_aside_corrupt_index(index_path)
            _index_load_failed = False

        write_atomic(index_path, _dump_index(index))

        # Update cache
        _index_cache = index
        _index_mtime = index_path.stat().st_mtime


# The WebFetch hook is killed at 5s. A waiter killed after its queue
# file was written leaves that file with no index entry, so it gives up
# first and lets the caller remove the file.
_LOCK_TIMEOUT_SECONDS = 3.0


@contextlib.contextmanager
def _index_lock() -> Iterator[None]:
    """Hold an exclusive lock across one load-modify-write of the index.

    Parallel WebFetch calls run one hook process each. ``write_atomic``
    keeps the file whole but cannot stop the last writer from dropping
    entries the others added, which left staged captures no index entry
    points at. On a platform with neither ``fcntl`` nor ``msvcrt`` no
    lock is taken.

    Raises:
        TimeoutError: if the lock is still held by another process after
            ``_LOCK_TIMEOUT_SECONDS``.

    """
    with file_lock(_get_index_path(), timeout=_LOCK_TIMEOUT_SECONDS):
        yield


def get_index_stats() -> dict[str, int]:
    """Get statistics about the index."""
    index = _load_index()
    return {
        "total_entries": len(index.get("entries", {})),
        "total_hashes": len(index.get("hashes", {})),
        "urls": sum(1 for e in index.get("entries", {}).values() if "url" in e),
        "local_docs": sum(1 for e in index.get("entries", {}).values() if "path" in e),
    }
