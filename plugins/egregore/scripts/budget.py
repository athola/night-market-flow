"""Egregore token budget tracking.

Tracks token usage within budget windows and manages cooldown
periods after rate limits.

``python3 budget.py status`` prints the status the summon loop checks, and
``record-rate-limit --minutes N`` starts the cooldown it looks for.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from _vendored_leyline_atomic_file import write_atomic
from window import parse_rfc3339


@dataclass
class Budget:
    """Token budget state for an egregore session window."""

    window_type: str = "5h"
    window_started_at: str | None = None
    estimated_tokens_used: int = 0
    session_count: int = 0
    last_rate_limit_at: str | None = None
    cooldown_until: str | None = None

    def record_rate_limit(self, cooldown_minutes: int) -> None:
        """Record a rate limit event and extend the cooldown.

        A later cooldown already on record is kept. One that does not parse
        gives way to the new one.

        Args:
            cooldown_minutes: Number of minutes to stay in cooldown.

        """
        now = datetime.now(timezone.utc)
        self.last_rate_limit_at = now.isoformat()
        until = now + timedelta(minutes=cooldown_minutes)
        recorded = parse_rfc3339(self.cooldown_until) if self.cooldown_until else None
        if recorded is None or recorded < until:
            self.cooldown_until = until.isoformat()


#: Share of a token limit, in percent, at which each status begins.
STATUS_FLOORS = ((95.0, "exhausted"), (80.0, "critical"), (60.0, "warning"))

RECOMMENDATIONS = {
    "ok": "continue",
    "warning": "log it and continue with care",
    "critical": "save state and prepare to exit",
    "exhausted": "save state and exit now",
}


def is_in_cooldown(budget: Budget, now: datetime | None = None) -> bool:
    """Check whether the budget is currently in a cooldown period.

    Args:
        budget: The budget to check.
        now: The instant to compare with. Defaults to the clock.

    Returns:
        True if cooldown_until is set and either in the future or
        unparsable (an unknown reset is treated as still active).

    """
    if budget.cooldown_until is None:
        return False
    cooldown = parse_rfc3339(budget.cooldown_until)
    # A hand-edited value that does not parse is an unknown reset, not a
    # past one: resuming into the limit is the failure this guards.
    return cooldown is None or cooldown > (now or datetime.now(timezone.utc))


def budget_status(
    budget: Budget,
    *,
    now: datetime | None = None,
    token_limit: int | None = None,
) -> dict[str, Any]:
    """Report the budget as the orchestrator reads it.

    ``token_limit`` is the caller's. The budget file records no limit and
    the size of a usage window is not published, so without one the
    utilization is None and only a cooldown can stop the run.
    """
    cooling = is_in_cooldown(budget, now)
    used = budget.estimated_tokens_used
    percent = None if token_limit is None else round(100 * used / token_limit, 1)
    status = "ok"
    if cooling:
        status = "exhausted"
    elif percent is not None:
        status = next((name for floor, name in STATUS_FLOORS if percent >= floor), "ok")
    return {
        "status": status,
        "utilization_pct": percent,
        "tokens_remaining": (
            None if token_limit is None else max(0, token_limit - used)
        ),
        "estimated_tokens_used": used,
        "cooldown_active": cooling,
        "cooldown_until": budget.cooldown_until,
        "recommendation": RECOMMENDATIONS[status],
    }


def save_budget(budget: Budget, path: Path) -> None:
    """Serialize a Budget to a JSON file.

    Args:
        budget: The budget state to save.
        path: File path to write JSON to.

    """
    path.parent.mkdir(parents=True, exist_ok=True)
    data = asdict(budget)
    write_atomic(path, json.dumps(data, indent=2) + "\n", mode=None)


def load_budget(path: Path) -> Budget:
    """Load a Budget from a JSON file.

    If the file does not exist, returns a default Budget.

    Args:
        path: File path to read JSON from.

    Returns:
        A Budget instance.

    """
    if not path.exists():
        return Budget()

    data = json.loads(path.read_text())
    known_fields = {f.name for f in fields(Budget)}
    filtered = {k: v for k, v in data.items() if k in known_fields}
    return Budget(**filtered)


def _positive(value: str) -> int:
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("must be above zero")
    return number


def main(argv: Sequence[str] | None = None) -> int:
    """Print the status of a budget file as JSON, recording a limit if asked."""
    parser = argparse.ArgumentParser(prog="budget.py")
    sub = parser.add_subparsers(dest="command", required=True)
    status = sub.add_parser("status", help="print the current budget status")
    status.add_argument(
        "path", nargs="?", type=Path, default=Path(".egregore/budget.json")
    )
    status.add_argument("--token-limit", type=_positive)
    record = sub.add_parser("record-rate-limit", help="start or extend a cooldown")
    record.add_argument(
        "path", nargs="?", type=Path, default=Path(".egregore/budget.json")
    )
    record.add_argument("--minutes", type=_positive, required=True)
    args = parser.parse_args(argv)
    if args.command == "record-rate-limit":
        budget = load_budget(args.path)
        budget.record_rate_limit(args.minutes)
        save_budget(budget, args.path)
        print(json.dumps(budget_status(budget), indent=2))
        return 0
    if not args.path.exists():
        print(f"no budget file at {args.path}", file=sys.stderr)
        return 1
    report = budget_status(load_budget(args.path), token_limit=args.token_limit)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
