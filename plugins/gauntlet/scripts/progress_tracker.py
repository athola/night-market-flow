"""CLI for displaying developer challenge progress statistics."""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path
from typing import Any

# sys.path must be extended before gauntlet imports so this script works
# when invoked directly (not via the installed package).
_SCRIPTS_DIR = Path(__file__).parent
sys.path.insert(0, str(_SCRIPTS_DIR.parent / "src"))

from gauntlet.knowledge_store import KnowledgeStore  # noqa: E402 - path set above
from gauntlet.models import (  # noqa: E402 - path set above
    AnswerRecord,
    DeveloperProgress,
    first_attempts,
)
from gauntlet.progress import ProgressTracker  # noqa: E402 - path set above
from gauntlet.retention import (  # noqa: E402 - path set above
    Status,
    calibration,
    retention_by_entry,
)

_ALL_CATEGORIES = [
    "business_logic",
    "architecture",
    "data_flow",
    "api_contract",
    "pattern",
    "dependency",
    "error_handling",
]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Show developer challenge progress statistics.",
    )
    parser.add_argument(
        "gauntlet_dir",
        type=Path,
        help="Path to the .gauntlet directory.",
    )
    parser.add_argument(
        "--developer",
        default="anonymous",
        help="Developer ID (e.g. git email).",
    )
    parser.add_argument(
        "--record",
        metavar="JSON",
        help=(
            "Persist an answer record instead of printing stats. Accepts a JSON "
            "object with the AnswerRecord fields. Used by reviewing agents "
            "outside the challenge loop, such as /pr-review --interactive."
        ),
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text).",
    )
    return parser


def _record_answer(tracker: ProgressTracker, developer: str, raw: str) -> int:
    """Persist one answer record supplied as JSON on the command line.

    This is a trust boundary: the payload arrives from another process, so
    both the JSON and the record fields are validated before anything is
    written. A rejected payload persists nothing.
    """
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"error: --record is not valid JSON: {exc}", file=sys.stderr)
        return 1

    if not isinstance(payload, dict):
        print("error: --record must be a JSON object", file=sys.stderr)
        return 1

    # record_answer() stamps answered_at with the current time, so callers
    # do not supply it. from_dict still requires the key to be present.
    payload.setdefault("answered_at", "")

    try:
        record = AnswerRecord.from_dict(payload)
    except (KeyError, TypeError, ValueError) as exc:
        print(f"error: invalid answer record: {exc}", file=sys.stderr)
        return 1

    progress = tracker.get_or_create(developer)
    counted = tracker.record_answer(progress, record)
    note = "" if counted else " as a retry, not scored"
    print(
        f"recorded {record.result} on {record.category}{note} "
        f"(streak {progress.streak}, {len(progress.history)} total)"
    )
    return 0


def _stats(gauntlet_dir: Path, progress: DeveloperProgress) -> dict[str, Any]:
    """Summarize *progress*; None means no evidence, which is not zero."""
    now = datetime.datetime.now(datetime.timezone.utc)
    scored = {r.category for r in first_attempts(progress.history)}
    categories = [*_ALL_CATEGORIES, *sorted(scored - set(_ALL_CATEGORIES))]
    standings = retention_by_entry(progress.history)
    entries = KnowledgeStore(gauntlet_dir).load(include_annotations=True)
    entry_ids = {entry.id for entry in entries if entry.challengeable}
    counts = dict.fromkeys((s.value for s in Status), 0)
    for standing in standings.values():
        counts[standing.status.value] += 1
    counts[Status.UNTESTED.value] = len(entry_ids - standings.keys())
    # Review probes and bank problems have standings too, but no entry the
    # engine could draw, so listing them would ask for an impossible retest.
    due = sorted(
        (e for e in entry_ids & standings.keys() if standings[e].is_due(now)),
        key=lambda e: (-standings[e].overdue(now), e),
    )
    return {
        "developer_id": progress.developer_id,
        "accuracy": round(progress.overall_accuracy(), 3) if scored else None,
        "streak": progress.streak,
        "total_challenges": len(progress.history),
        "last_session": max(progress.last_seen.values(), default="never"),
        "by_category": {
            cat: round(progress.category_accuracy(cat), 3) if cat in scored else None
            for cat in categories
        },
        "untested_categories": [c for c in _ALL_CATEGORIES if c not in scored],
        "retention": counts,
        "due_for_retest": due,
        "holding_entries": sorted(
            entry_id for entry_id, s in standings.items() if s.status is Status.HOLDING
        ),
        "sure_but_wrong": sorted(
            entry_id for entry_id, s in standings.items() if s.sure_but_wrong
        ),
        "calibration": calibration(progress.history),
    }


def _percent(value: float | None) -> str:
    return "untested" if value is None else f"{value:.1%}"


def _print_text(stats: dict[str, Any]) -> None:
    print(f"Developer : {stats['developer_id']}")
    print(f"Accuracy  : {_percent(stats['accuracy'])} (first answers)")
    print(f"Streak    : {stats['streak']}")
    print(f"Total     : {stats['total_challenges']}")
    print(f"Last seen : {stats['last_session']}")
    print("\nBy category:")
    for cat, accuracy in stats["by_category"].items():
        print(f"  {cat:<20} {_percent(accuracy)}")
    print("\nEntries:")
    for status, count in stats["retention"].items():
        print(f"  {status:<20} {count}")
    for title, key in (
        ("Due for a retest", "due_for_retest"),
        ("Sure but wrong", "sure_but_wrong"),
        ("Holding", "holding_entries"),
    ):
        if stats[key]:
            print(f"\n{title}: {', '.join(stats[key])}")
    for level, row in stats["calibration"].items():
        if row["answers"]:
            print(f"\nWhen {level}: right {row['right']} of {row['answers']}")


def main(argv: list[str] | None = None) -> int:
    """Record an answer with ``--record``, or print progress stats."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    tracker = ProgressTracker(args.gauntlet_dir)

    if args.record is not None:
        return _record_answer(tracker, args.developer, args.record)

    stats = _stats(args.gauntlet_dir, tracker.get_or_create(args.developer))
    if args.format == "json":
        print(json.dumps(stats, indent=2))
    else:
        _print_text(stats)
    return 0


if __name__ == "__main__":
    sys.exit(main())
