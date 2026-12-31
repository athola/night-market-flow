"""The one answer to "is there work for the egregore loop to drive?".

The hooks import it, ``manifest.py next`` asks it, and ``watchdog.sh`` runs
it, so that whatever stops the loop stops all of them. ``hooks/loop-band.tsx``
repeats the rule for display and ``mod-tests`` holds it to the same answers.

IMPORTANT: Must use Python 3.9 compatible syntax and the standard library.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

# Statuses that indicate remaining work
ACTIVE_STATUSES = ("active", "paused", "pending")

DEFAULT_WINDOW = "5h"

_WINDOW = re.compile(r"([1-9]\d*)([mhdw])")
_UNITS = {"m": "minutes", "h": "hours", "d": "days", "w": "weeks"}


def parse_window(value: str) -> timedelta:
    """Read a time window such as ``5h`` or ``7d``.

    Raises:
        ValueError: If *value* is not a positive count and m, h, d or w.

    """
    match = _WINDOW.fullmatch(str(value).strip())
    if not match:
        msg = f"time window {value!r} is not a count and a unit (30m, 5h, 7d, 2w)"
        raise ValueError(msg)
    return timedelta(**{_UNITS[match[2]]: int(match[1])})


def is_bounded(data: dict) -> bool:
    """Report whether the run stops when its time window expires."""
    return data.get("mode") == "bounded" or data.get("indefinite") is False


def window_expired(data: dict, now: Optional[datetime] = None) -> bool:
    """Report whether a bounded run is past its window.

    A window or a start time that cannot be read counts as expired: a run
    that was asked to be bounded must not become unbounded.
    """
    if not is_bounded(data):
        return False
    try:
        window = parse_window(data.get("time_window") or DEFAULT_WINDOW)
        text = str(data.get("started_at") or data.get("created_at"))
        started = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return True
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    return (now or datetime.now(timezone.utc)) >= started + window


def stop_reason(data: dict) -> Optional[str]:
    """Say why the loop must not run, whatever work is left, or None."""
    if data.get("dismissed_at"):
        return "dismissed"
    if window_expired(data):
        return "time window expired"
    return None


def get_items(data: dict) -> list:
    """Get work items from manifest, supporting both key names."""
    items = data.get("work_items") or data.get("items") or []
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


def remaining_items(data: dict) -> list:
    """Return the items the loop still has to drive."""
    if stop_reason(data):
        return []
    return [i for i in get_items(data) if i.get("status") in ACTIVE_STATUSES]


def main(argv: list[str]) -> int:
    """Print how many items the manifest at ``argv[0]`` leaves to drive."""
    try:
        data: Any = json.loads(Path(argv[0]).read_text())
    except (OSError, ValueError) as exc:
        print(f"loop_state: {exc}", file=sys.stderr)
        return 1
    if not isinstance(data, dict):
        print("loop_state: the manifest is not a JSON object", file=sys.stderr)
        return 1
    print(len(remaining_items(data)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
