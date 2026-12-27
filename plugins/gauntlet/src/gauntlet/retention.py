"""What a developer still knows, judged by answers given after a gap.

An answer given minutes after the explanation measures reading. Only a
pass that comes at least ``COLD_GAP`` after the last exposure to an entry
moves it forward. ADR-0035 records the evidence, and what it does not
show: spacing helps, no particular interval is known to be best, and the
intervals here are chosen for being few.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

from gauntlet.models import AnswerRecord, Confidence, first_attempts

# Elapsed time, not calendar days: with UTC dates, two answers ten minutes
# apart can fall on different days.
COLD_GAP = dt.timedelta(hours=12)

# How long after a cold pass an entry comes back, before and after it holds.
RETEST_AFTER = dt.timedelta(days=7)
HOLDING_RETEST_AFTER = dt.timedelta(days=30)

_COLD_PASSES_TO_HOLD = 2


class Status(str, Enum):
    """How far an entry has come. ``UNTESTED`` is absence of evidence."""

    UNTESTED = "untested"
    OPEN = "open"
    RETESTING = "retesting"
    HOLDING = "holding"

    def __str__(self) -> str:
        """Serialize as the raw string value."""
        return self.value


@dataclass
class Retention:
    """One answered entry's standing. An unanswered entry has none."""

    last_exposure: dt.datetime
    last_cold_pass: dt.datetime | None = None
    cold_passes: int = 0
    sure_but_wrong: bool = False

    @property
    def status(self) -> Status:
        """Return the standing the cold passes since the last miss support."""
        if self.cold_passes == 0:
            return Status.OPEN
        if self.cold_passes < _COLD_PASSES_TO_HOLD:
            return Status.RETESTING
        return Status.HOLDING

    def overdue(self, now: dt.datetime) -> dt.timedelta:
        """Return how long the next answer has been worth asking for.

        Negative while it is too soon. Worked out by subtraction, because
        adding the wait to a stored date near year 9999 overflows.
        """
        if self.last_cold_pass is None:
            return now - self.last_exposure - COLD_GAP
        holding = self.status is Status.HOLDING
        wait = HOLDING_RETEST_AFTER if holding else RETEST_AFTER
        return now - self.last_cold_pass - wait

    def is_due(self, now: dt.datetime) -> bool:
        """Return True once an answer would say something new."""
        return self.overdue(now) >= dt.timedelta(0)

    def _apply(self, record: AnswerRecord, at: dt.datetime, cold: bool) -> None:
        if not record.earned_credit():
            self.cold_passes = 0
            self.last_cold_pass = None
            if record.confidence is Confidence.SURE:
                self.sure_but_wrong = True
        elif cold:
            self.cold_passes += 1
            self.last_cold_pass = at
            # One later pass is not enough: a corrected high-confidence
            # error can return.
            if self.status is Status.HOLDING:
                self.sure_but_wrong = False


def retention_by_entry(history: Iterable[AnswerRecord]) -> dict[str, Retention]:
    """Fold *history*, oldest first, into one standing per answered entry.

    A retry of the same challenge is exposure but is never scored.
    """
    states: dict[str, Retention] = {}
    seen: set[str] = set()
    for record in history:
        at = record.answered_time()
        if at is None:
            continue
        state = states.get(record.knowledge_entry_id)
        cold = state is None or at - state.last_exposure >= COLD_GAP
        if state is None:
            state = states[record.knowledge_entry_id] = Retention(last_exposure=at)
        state.last_exposure = at
        if record.challenge_id not in seen:
            seen.add(record.challenge_id)
            state._apply(record, at, cold)
    return states


def calibration(history: Iterable[AnswerRecord]) -> dict[str, dict[str, int]]:
    """Count right first answers under each stated confidence."""
    table = {level.value: {"answers": 0, "right": 0} for level in Confidence}
    for record in first_attempts(history):
        if record.confidence is not None:
            row = table[record.confidence.value]
            row["answers"] += 1
            row["right"] += record.earned_credit()
    return table
