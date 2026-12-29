"""The exact tests behind the self-improvement loop's verdicts."""

from __future__ import annotations

import random
import re
from pathlib import Path

import pytest

from abstract.evidence import (
    ALPHA,
    compare_pairs,
    compare_runs,
    gain_is_possible,
    tasks_needed,
)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("counts", "verdict"),
    [
        # Fisher's one-sided p by hand: C(10,10)*C(20,10)/C(30,20) = 0.0061.
        ((10, 20, 10, 10), "gain"),
        ((20, 20, 7, 10), "loss"),
        # 0% to 100% on one run each: an even chance, not a recovery.
        ((0, 1, 1, 1), "unproven"),
        ((14, 20, 8, 10), "unproven"),
        ((20, 20, 10, 10), "unproven"),
        ((0, 0, 10, 10), "unproven"),
        ((5, 10, 0, 0), "unproven"),
    ],
)
def test_run_counts_decide_the_verdict(
    counts: tuple[int, int, int, int], verdict: str
) -> None:
    assert compare_runs(*counts) == verdict


@pytest.mark.unit
def test_an_edit_that_changes_nothing_is_rarely_called_a_gain() -> None:
    """The defect ADR-0041 records: comparing rates promoted about half."""
    rng = random.Random(1)
    for rate in (0.5, 0.7, 0.9):
        verdicts = [
            compare_runs(
                sum(rng.random() < rate for _ in range(20)),
                20,
                sum(rng.random() < rate for _ in range(10)),
                10,
            )
            for _ in range(2000)
        ]
        assert verdicts.count("gain") / 2000 <= ALPHA + 0.01
        assert verdicts.count("loss") / 2000 <= ALPHA + 0.01


@pytest.mark.unit
def test_a_perfect_baseline_leaves_no_room_for_a_gain() -> None:
    assert not gain_is_possible(20, 20, 10)
    assert not gain_is_possible(18, 20, 10)
    assert gain_is_possible(12, 20, 10)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("gained", "lost", "verdict"),
    [
        (4, 0, "unproven"),
        (5, 0, "gain"),
        (0, 5, "loss"),
        (6, 2, "unproven"),
        (0, 0, "unproven"),
    ],
)
def test_paired_tasks_are_judged_on_the_ones_that_differ(
    gained: int, lost: int, verdict: str
) -> None:
    assert compare_pairs(gained, lost) == verdict


@pytest.mark.unit
def test_the_best_of_several_edits_needs_fresh_tasks() -> None:
    """Eight edits that do nothing, and the best of them judged two ways.

    On the tasks that picked it, the winner passes the test far more often
    than ALPHA allows. On tasks it has not met, it does not. This is why the
    recorder lets a task judge a skill only once (ADR-0042).
    """
    rng = random.Random(11)

    def tried(passed_before: list[bool]) -> tuple[int, int]:
        after = [rng.random() < 0.5 for _ in passed_before]
        pairs = list(zip(passed_before, after))
        return pairs.count((False, True)), pairs.count((True, False))

    same = fresh = 0
    for _ in range(1000):
        chosen_on, confirmed_on = (
            [rng.random() < 0.5 for _ in range(30)] for _ in range(2)
        )
        best = max((tried(chosen_on) for _ in range(8)), key=lambda t: t[0] - t[1])
        same += compare_pairs(*best) == "gain"
        fresh += compare_pairs(*tried(confirmed_on)) == "gain"
    assert same / 1000 > 2 * ALPHA
    assert fresh / 1000 <= ALPHA + 0.01


@pytest.mark.unit
def test_impossible_counts_are_refused() -> None:
    with pytest.raises(ValueError, match="not a count"):
        compare_runs(3, 2, 1, 1)
    with pytest.raises(ValueError, match="not a count"):
        compare_pairs(-1, 3)


def test_the_guide_table_matches_the_paired_test() -> None:
    """A reader without this code gets the same verdict from the table."""
    guide = (
        Path(__file__).resolve().parents[2]
        / "skills/subagent-testing/modules/testing-patterns.md"
    ).read_text(encoding="utf-8")
    table = guide.split("| Broken by the skill |", 1)[1].split("\n\n", 1)[0]
    rows = [
        (int(lost), int(gained))
        for lost, gained in re.findall(r"^\| (\d+) \| (\d+) \|$", table, re.MULTILINE)
    ]

    assert [lost for lost, _ in rows] == [0, 1, 2, 3, 4]
    for lost, gained in rows:
        assert compare_pairs(gained, lost) == "gain"
        assert compare_pairs(gained - 1, lost) == "unproven"


def test_the_best_of_several_drafts_needs_a_stronger_result() -> None:
    """Four drafts share the 5% that one edit gets."""
    assert compare_pairs(7, 1) == "gain"
    assert compare_pairs(7, 1, drafts=4) == "unproven"
    assert compare_pairs(7, 0, drafts=4) == "gain"


def test_several_drafts_do_not_hide_a_loss() -> None:
    assert compare_pairs(1, 7, drafts=4) == "loss"


def test_a_comparison_has_at_least_one_draft() -> None:
    with pytest.raises(ValueError, match="draft"):
        compare_pairs(5, 0, drafts=0)


def test_tasks_needed_says_how_many_would_settle_a_lean() -> None:
    """At 20 fixed and 12 broken in 100, about twice as many tasks decide it."""
    needed = tasks_needed(20, 12, 100, drafts=4)
    assert needed is not None and 200 <= needed <= 300
    scaled = needed / 100
    assert compare_pairs(int(20 * scaled), int(12 * scaled), drafts=4) == "gain"


@pytest.mark.parametrize(("gained", "lost"), [(3, 3), (2, 5), (0, 0), (51, 50)])
def test_tasks_needed_is_none_without_a_lean_worth_chasing(
    gained: int, lost: int
) -> None:
    assert tasks_needed(gained, lost, 200) is None
