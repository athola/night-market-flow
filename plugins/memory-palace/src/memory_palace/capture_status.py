"""Read and record what was decided about a captured page.

A capture hook writes ``status: pending_review``. Two parties may change
it, and the difference is a trust boundary. The index drain sorts
captures by rule and writes ``triaged`` or ``archived``. A person writes
``approved`` or ``rejected``. Only ``approved`` lets the research
interceptor put the text in front of a session, because unread web text
served as knowledge is a prompt-injection path.

Standard library only: the capture hook reads statuses on every fetch.
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from pathlib import Path

from memory_palace._vendored_leyline_atomic_file import write_atomic

PENDING = frozenset({"pending", "pending_review"})
TRIAGED = "triaged"
ARCHIVED = "archived"
APPROVED = "approved"
REJECTED = "rejected"
_DECISIONS = frozenset({TRIAGED, ARCHIVED, APPROVED, REJECTED})

#: What the capture hooks name their files. A note a person filed in the
#: same directory carries neither prefix.
CAPTURE_PREFIXES = ("webfetch-", "websearch-")

_FRONTMATTER = re.compile(r"\A---\n(.*?\n)---(?:\n|\Z)", re.DOTALL)
_STATUS = re.compile(r"^status:[ \t]*[\"']?([\w-]+)", re.MULTILINE)
_REVIEW_LINES = re.compile(r"^(?:status|reviewed_(?:by|at)):.*\n", re.MULTILINE)


def read_status(path: Path) -> str | None:
    """Return the status in ``path``'s frontmatter, or None if it has none."""
    header = _FRONTMATTER.match(path.read_text(encoding="utf-8"))
    found = _STATUS.search(header.group(1)) if header else None
    return found.group(1).lower() if found else None


def needs_review(path: Path) -> bool:
    """Say whether nothing has been decided about the capture yet."""
    return (read_status(path) or "pending") in PENDING


def set_status(path: Path, status: str, *, by: str) -> bool:
    """Record a decision in ``path``'s frontmatter and who made it.

    Returns False for a file without frontmatter, which is left alone.
    The modification time is kept: the queue deletes its oldest files, so
    a review must not make an old capture look new.
    """
    if status not in _DECISIONS:
        msg = f"unknown status {status!r}, expected one of {sorted(_DECISIONS)}"
        raise ValueError(msg)
    text = path.read_text(encoding="utf-8")
    header = _FRONTMATTER.match(text)
    if header is None:
        return False
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    kept = _REVIEW_LINES.sub("", header.group(1))
    decision = f'status: {status}\nreviewed_by: {by}\nreviewed_at: "{now}"\n'
    times = path.stat()
    write_atomic(path, f"---\n{kept}{decision}---\n{text[header.end() :]}", mode=None)
    os.utime(path, ns=(times.st_atime_ns, times.st_mtime_ns))
    return True
