"""Progress tracking for the gauntlet plugin."""

from __future__ import annotations

import contextlib
import datetime
import json
import logging
import random
import re
from pathlib import Path

from gauntlet._vendored_leyline_atomic_file import write_atomic
from gauntlet.models import (
    AnswerRecord,
    DeveloperProgress,
    KnowledgeEntry,
    first_attempts,
)
from gauntlet.retention import retention_by_entry

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_log = logging.getLogger(__name__)

_SAFE_RE = re.compile(r"[^a-zA-Z0-9_.-]")

# Category accuracy below this counts as "weak" and gets extra selection weight.
_WEAK_CATEGORY_ACCURACY_THRESHOLD = 0.5

# Matches the unseen bonus: a lapsed entry is as informative as a new one.
_DUE_BONUS = 2.0


def _sanitize(developer_id: str) -> str:
    """Convert an arbitrary developer ID (e.g. email) to a safe filename stem."""
    return _SAFE_RE.sub("_", developer_id)


def private_dir(path: Path) -> Path:
    """Create *path* so that git never offers its contents for commit.

    Progress files are named after developer emails, and the state files
    hold a pending answer. The ignore file sits inside the directory, so it
    holds whether or not a graph build ever wrote ``.gauntlet/.gitignore``.
    """
    path.mkdir(parents=True, exist_ok=True)
    ignore = path / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n")
    return path


# ---------------------------------------------------------------------------
# ProgressTracker
# ---------------------------------------------------------------------------


class ProgressTracker:
    """Persist and query developer challenge progress."""

    def __init__(self, gauntlet_dir: Path) -> None:
        """Bind the tracker to the ``progress`` subdirectory of *gauntlet_dir*."""
        self._progress_dir = gauntlet_dir / "progress"

    # ------------------------------------------------------------------
    # Load / save
    # ------------------------------------------------------------------

    def _path_for(self, developer_id: str) -> Path:
        return self._progress_dir / f"{_sanitize(developer_id)}.json"

    def get_or_create(self, developer_id: str) -> DeveloperProgress:
        """Load existing progress from disk, or return a fresh record."""
        path = self._path_for(developer_id)
        if path.exists():
            try:
                return DeveloperProgress.from_dict(json.loads(path.read_text()))
            except (ValueError, TypeError, KeyError) as exc:
                # JSONDecodeError and a retired enum value are both ValueError.
                # Keep the unreadable file so the next save() cannot erase it.
                # A second corruption gets a timestamped name so it cannot
                # replace the first backup.
                aside = path.with_suffix(".json.corrupt")
                if aside.exists():
                    stamp = datetime.datetime.now(datetime.timezone.utc).strftime(
                        "%Y%m%dT%H%M%S%fZ"
                    )
                    aside = path.with_suffix(f".json.{stamp}.corrupt")
                _log.warning(
                    "unreadable progress file %s (%s); moved to %s",
                    path,
                    exc,
                    aside,
                )
                # A concurrent load may already have moved it aside.
                with contextlib.suppress(FileNotFoundError):
                    path.replace(aside)
        return DeveloperProgress(developer_id=developer_id)

    def save(self, progress: DeveloperProgress) -> None:
        """Persist *progress* to disk."""
        private_dir(self._progress_dir)
        path = self._path_for(progress.developer_id)
        write_atomic(path, json.dumps(progress.to_dict(), indent=2), mode=None)

    def rekey(self, ids: dict[str, str]) -> None:
        """Move every developer's history from old entry ids to new ones."""
        if not ids:
            return
        for path in sorted(self._progress_dir.glob("*.json")):
            try:
                progress = DeveloperProgress.from_dict(json.loads(path.read_text()))
            except (ValueError, TypeError, KeyError) as exc:
                # get_or_create sets an unreadable file aside when it is next
                # loaded, so leave it untouched here.
                _log.warning("not rekeying unreadable %s: %s", path, exc)
                continue
            stale = [r for r in progress.history if r.knowledge_entry_id in ids]
            seen = [old for old in progress.last_seen if old in ids]
            if not stale and not seen:
                continue
            for record in stale:
                record.knowledge_entry_id = ids[record.knowledge_entry_id]
            for old in seen:
                when = progress.last_seen.pop(old)
                new = ids[old]
                progress.last_seen[new] = max(when, progress.last_seen.get(new, when))
            self.save(progress)

    # ------------------------------------------------------------------
    # Recording
    # ------------------------------------------------------------------

    def record_answer(
        self,
        progress: DeveloperProgress,
        record: AnswerRecord,
    ) -> bool:
        """Append a result to history, update streak, and auto-save.

        ``record.answered_at`` is stamped with the current UTC time. Returns
        False for a retry of a challenge already answered: it is kept, and
        changes neither the streak nor any score.
        """
        is_first = all(r.challenge_id != record.challenge_id for r in progress.history)
        record.answered_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
        progress.history.append(record)
        progress.last_seen[record.knowledge_entry_id] = record.answered_at

        if is_first:
            progress.streak = progress.streak + 1 if record.earned_credit() else 0

        self.save(progress)
        return is_first

    # ------------------------------------------------------------------
    # Selection
    # ------------------------------------------------------------------

    def select_entry(
        self,
        progress: DeveloperProgress,
        entries: list[KnowledgeEntry],
        now: datetime.datetime | None = None,
    ) -> KnowledgeEntry:
        """Weighted random selection of the next knowledge entry.

        Weight components per entry:
        - Base weight: 1.0
        - Unseen (not in last_seen): +2.0
        - Due for a retest (see ``gauntlet.retention``): +2.0
        - Weak category (below average accuracy): proportional bonus
        - Untested category (no history for it): +1.5
        """
        weights: list[float] = []
        seen_ids = set(progress.last_seen.keys())
        now = now or datetime.datetime.now(datetime.timezone.utc)
        history = tuple(progress.history)
        retention = retention_by_entry(history)

        by_category: dict[str, list] = {}
        for r in first_attempts(history):
            by_category.setdefault(r.category, []).append(r)

        for entry in entries:
            w = 1.0
            if entry.id not in seen_ids:
                w += 2.0
            standing = retention.get(entry.id)
            if standing is not None and standing.is_due(now):
                w += _DUE_BONUS

            cat_records = by_category.get(entry.category, [])
            if not cat_records:
                w += 1.5
            else:
                accuracy = sum(r.score() for r in cat_records) / len(cat_records)
                # weak category: below-threshold accuracy gets extra weight
                if accuracy < _WEAK_CATEGORY_ACCURACY_THRESHOLD:
                    w += (_WEAK_CATEGORY_ACCURACY_THRESHOLD - accuracy) * 2.0

            weights.append(w)

        return random.choices(entries, weights=weights, k=1)[0]
