"""Shared text utilities for memory-palace hooks and scripts."""

from __future__ import annotations

import re
from typing import Any

# Redaction, not detection: anything shaped like a credential is dropped
# before it can be written to a file that outlives the session.
SECRET_PATTERN = re.compile(
    r"((?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}"
    r"|api[_-]?key\s*[:=]\s*\S+|(?:pass(?:word|wd)?|secret|token)\s*[:=]\s*\S+)",
    re.IGNORECASE,
)


def storable(value: Any) -> Any:
    """Return parsed JSON with every half of a cut emoji turned into ``?``.

    JavaScript counts an emoji as two characters and may cut a string
    between them. JSON carries the half, and Python raises when it writes
    or hashes it as UTF-8. Call this where outside JSON is read, and
    nothing after it has to know.
    """
    if isinstance(value, str):
        return value.encode("utf-8", errors="replace").decode("utf-8")
    if isinstance(value, list):
        return [storable(item) for item in value]
    if isinstance(value, dict):
        return {storable(key): storable(item) for key, item in value.items()}
    return value


def slugify(text: str, max_length: int = 50) -> str:
    """Convert text to URL-safe slug."""
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower())
    slug = slug.strip("-")
    if len(slug) > max_length:
        slug = slug[:max_length].rsplit("-", 1)[0]
    return slug or "untitled"
