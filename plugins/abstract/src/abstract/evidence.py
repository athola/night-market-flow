"""Decide whether run counts support a claim that a change helped or hurt.

Runs vary, so the higher of two rates is often luck (ADR-0041 has the
measurements). Each verdict here comes from a one-sided exact test, and a
difference the runs cannot support is ``unproven``: a third answer, because
"no gain shown" is not "it got worse".

``ALPHA`` holds for one edit judged on tasks that did not help choose it.
Testing the best of several edits on the same tasks needs ``drafts``, which
divides it between them (ADR-0042).

Standard library only: the hooks run under the operator's bare python3.
"""

from __future__ import annotations

from math import comb
from typing import Literal

Verdict = Literal["gain", "loss", "unproven"]

#: Chance of a false verdict accepted in each direction.
ALPHA = 0.05


def _check(passes: int, runs: int) -> None:
    if not 0 <= passes <= runs:
        raise ValueError(f"{passes} passes out of {runs} runs is not a count")


def _chance_of_gain(
    before_passes: int, before_runs: int, after_passes: int, after_runs: int
) -> float:
    """Chance of this many passes after, or more, if the change did nothing.

    Fisher's exact test: hold the pooled pass count and ask how often a
    random split of the runs puts at least ``after_passes`` of them after.
    """
    passes = before_passes + after_passes
    splits = sum(
        comb(after_runs, k) * comb(before_runs, passes - k)
        for k in range(after_passes, min(after_runs, passes) + 1)
    )
    return splits / comb(before_runs + after_runs, passes)


def compare_runs(
    before_passes: int, before_runs: int, after_passes: int, after_runs: int
) -> Verdict:
    """Verdict on two separate sets of runs, such as two time windows."""
    _check(before_passes, before_runs)
    _check(after_passes, after_runs)
    if _chance_of_gain(before_passes, before_runs, after_passes, after_runs) <= ALPHA:
        return "gain"
    # A loss is a gain in failures.
    if (
        _chance_of_gain(
            before_runs - before_passes,
            before_runs,
            after_runs - after_passes,
            after_runs,
        )
        <= ALPHA
    ):
        return "loss"
    return "unproven"


def gain_is_possible(before_passes: int, before_runs: int, after_runs: int) -> bool:
    """Whether a perfect set of later runs would count as a gain."""
    return compare_runs(before_passes, before_runs, after_runs, after_runs) == "gain"


def compare_pairs(gained: int, lost: int, drafts: int = 1) -> Verdict:
    """Verdict on tasks run once with each version (exact sign test).

    ``gained`` tasks passed only after the change and ``lost`` only before
    it. A task with the same result both times says nothing about which
    version is better. Fewer than five differing tasks prove nothing.

    ``drafts`` is how many edits ran on these tasks when this one is the best
    of them. The best of several is partly lucky, so a gain needs a
    proportionally smaller chance.
    """
    if drafts < 1:
        raise ValueError(f"{drafts} drafts: a comparison has at least one draft")
    differing = gained + lost
    _check(gained, differing)

    def chance(wins: int) -> float:
        ways = sum(comb(differing, k) for k in range(wins, differing + 1))
        return float(ways / 2**differing)

    if chance(gained) <= ALPHA / drafts:
        return "gain"
    if chance(lost) <= ALPHA:
        return "loss"
    return "unproven"


def tasks_needed(gained: int, lost: int, total: int, drafts: int = 1) -> int | None:
    """Return the size of a new comparison that would settle an unproven lean.

    Assumes the same rates again, so the chance of a gain at that size is
    about even. None when nothing leans to a gain, or when the lean is so
    slight that it would take over ten times the tasks.
    """
    if gained <= lost:
        return None
    for tenths in range(10, 101):
        won, broke = gained * tenths // 10, lost * tenths // 10
        if compare_pairs(won, broke, drafts) == "gain":
            return -(-total * tenths // 10)
    return None
