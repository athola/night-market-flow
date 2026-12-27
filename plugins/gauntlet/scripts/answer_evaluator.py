"""CLI for scoring a developer's answer against a challenge."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# sys.path must be extended before gauntlet imports so this script works
# when invoked directly (not via the installed package).
_SCRIPTS_DIR = Path(__file__).parent
sys.path.insert(0, str(_SCRIPTS_DIR.parent / "src"))
sys.path.insert(0, str(_SCRIPTS_DIR.parent / "hooks"))

from precommit_gate import (  # noqa: E402 - path set above
    _get_developer_id,
    _get_gauntlet_dir,
    _get_staged_hash,
    write_pass_token,
)

from gauntlet.models import (  # noqa: E402 - path set above
    AnswerRecord,
    Challenge,
    ChallengeResult,
    Confidence,
    Withheld,
)
from gauntlet.progress import ProgressTracker  # noqa: E402 - path set above
from gauntlet.scoring import evaluate_answer  # noqa: E402 - path set above


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Score a developer answer against a challenge.",
    )
    parser.add_argument(
        "challenge_json",
        type=Path,
        help="Path to a challenge JSON file (ignored under --gate).",
    )
    parser.add_argument(
        "answer",
        help="The developer's answer string.",
    )
    parser.add_argument(
        "--gate",
        action="store_true",
        help=(
            "Score the pending pre-commit gate challenge: on a pass, write "
            "the one-time token that releases the commit of the staged files."
        ),
    )
    parser.add_argument(
        "--record",
        type=Path,
        metavar="GAUNTLET_DIR",
        help="Save the result to this .gauntlet directory (implied by --gate).",
    )
    parser.add_argument(
        "--developer",
        default=None,
        help="Developer ID to record under (default: the git user email).",
    )
    parser.add_argument(
        "--confidence",
        choices=[c.value for c in Confidence],
        default=None,
        help="How sure the developer said they were, before the result.",
    )
    parser.add_argument(
        "--withhold",
        choices=[w.value for w in Withheld],
        default=None,
        help=(
            "Give a right answer no credit: it was a guess, it followed a "
            "hint, or the stated reason does not support it."
        ),
    )
    return parser


def _record(
    gauntlet_dir: Path,
    challenge: Challenge,
    result: ChallengeResult,
    args: argparse.Namespace,
) -> bool:
    """Save the scored answer where challenge selection reads it.

    Returns False, with the reason on stderr, when it cannot be saved.
    """
    record = AnswerRecord(
        challenge_id=challenge.id,
        knowledge_entry_id=challenge.knowledge_entry_id,
        challenge_type=challenge.type,
        category=challenge.category,
        difficulty=challenge.difficulty,
        result=result,
        confidence=Confidence(args.confidence) if args.confidence else None,
        withheld=Withheld(args.withhold) if args.withhold else None,
    )
    try:
        tracker = ProgressTracker(gauntlet_dir)
        progress = tracker.get_or_create(args.developer or _get_developer_id())
        counted = tracker.record_answer(progress, record)
    except OSError as exc:
        print(f"error: answer not recorded: {exc}", file=sys.stderr)
        return False
    if not counted:
        print("recorded as a retry: only the first answer is scored")
    return True


def main(argv: list[str] | None = None) -> int:
    """Score a submitted answer against a challenge file.

    Returns the process exit code: 0 when the answer was scored, non-zero
    when the challenge file is missing or unreadable, when ``--record``
    cannot save the answer, or when a ``--gate`` run cannot release the
    commit: no ``.gauntlet`` here, no readable pending gate challenge, or
    an unreadable staged set. A ``--gate`` pass that cannot be saved still
    releases the commit, because the developer did answer.

    Under ``--gate`` the challenge comes from the pending file the gate
    wrote, and the positional file is ignored. The caller's file carries
    its own answer, so scoring it would let anyone write the pass token.
    """
    parser = _build_parser()
    args = parser.parse_args(argv)
    if (args.confidence or args.withhold) and not (args.gate or args.record):
        parser.error("--confidence and --withhold need --record or --gate")

    pending_path: Path | None = None
    gauntlet_dir: Path | None = None
    if args.gate:
        gauntlet_dir = _get_gauntlet_dir()
        if gauntlet_dir is None:
            print("error: --gate needs a .gauntlet directory here", file=sys.stderr)
            return 1
        pending_path = gauntlet_dir / "state" / "pending_challenge.json"
        try:
            challenge = Challenge.from_dict(json.loads(pending_path.read_text()))
        except (OSError, ValueError, KeyError, TypeError):
            print(
                f"error: --gate needs the pending gate challenge: {pending_path}",
                file=sys.stderr,
            )
            return 1
    else:
        challenge_path: Path = args.challenge_json
        if not challenge_path.exists():
            print(f"error: challenge file not found: {challenge_path}", file=sys.stderr)
            return 1
        challenge = Challenge.from_dict(json.loads(challenge_path.read_text()))

    result = evaluate_answer(challenge, args.answer)
    print(result)
    record_dir = gauntlet_dir or args.record
    saved = record_dir is None or _record(record_dir, challenge, result, args)
    if gauntlet_dir is not None and pending_path is not None:
        if result is not ChallengeResult.PASS:
            return 0
        # A failing git call hashes to "", which the gate's own failing
        # call would match without any staged set behind it.
        staged_hash = _get_staged_hash()
        if not staged_hash:
            print("error: --gate cannot read the staged files", file=sys.stderr)
            return 1
        write_pass_token(gauntlet_dir, staged_hash)
        pending_path.unlink()
        return 0
    return 0 if saved else 1


if __name__ == "__main__":
    sys.exit(main())
