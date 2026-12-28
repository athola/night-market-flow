# ADR-0042: A Task Judges a Skill Once

**Date**: 2026-12-27
**Status**: Accepted
**Deciders**: Night Market Flow maintainers
**Related**: ADR-0041 (improvements need evidence),
`plugins/abstract/scripts/record_skill_improvement.py`,
`plugins/abstract/src/abstract/improvement_memory.py`

## Context

The maintainer asked what [Recursive Self-Editing][paper] could improve
here. In that paper a model writes edits to its own weights. Each round
makes eight candidates, grades them against the current model on 500 hidden
problems, and keeps the best one if it gained anything at all.

[paper]: https://arxiv.org/abs/2611.29513

Its loop has the same shape as the one in `abstract`, and it separates its
data by role. Problems the editor may read, problems that decide, and
problems that only report are three different sets. ADR-0041 had the first
split (`seen` tasks do not count). It listed the rest as a limit: nothing
stopped the same tasks from judging edit after edit until one passed.

## Decision

1. **A task judges a skill once.** The recorder stores the names of the
   tasks behind each verdict. A later comparison of the same skill leaves
   them out, and is refused when no other task remains.
2. **An edit that shows a loss is not adopted.** It is remembered, gets no
   version and no evaluation window, and the recorder exits 1. Before, it
   was recorded as a loss and versioned as the current skill.
3. **Three edits in a row without a gain stop the loop.** The recorder says
   so, and `skill-improver` leaves the skill for a person. An edit counts
   once, even when a comparison and a window both report on it.
4. **Choosing between two descriptions uses the paired test.** The guide
   picked the higher activation rate and showed 5 of 5 beating 2 of 5. That
   result is unproven.

## What it found here

Each row is the best of eight edits that change nothing, over 2,500 trials.
The false gain rate should stay at or below 5%.

| Tasks | True pass rate | Judged on the tasks that picked it | Judged on fresh tasks |
|-------|----------------|------------------------------------|-----------------------|
| 12 | 50% | 9.2% | 2.1% |
| 12 | 80% | 3.7% | 0.8% |
| 30 | 50% | 15.3% | 3.4% |
| 30 | 80% | 11.8% | 2.4% |
| 100 | 50% | 17.8% | 3.7% |
| 100 | 80% | 17.0% | 4.1% |

Keeping the best of eight on any positive difference accepts such an edit
in 79 to 87% of trials.

Replaying the queue with edits that never show a gain, one skill was edited
50 times in 50 rounds. Nothing would have stopped it.

## What the paper does and does not show

The gate score rose by 2.50 points over five rounds, and the score on
problems the loop never used rose by 1.45. The paper gives no interval for
either total and does not discuss the difference. Its third accepted edit
gained 0.10 points, which is 2 answers out of 2,000.

It is one run of one model on math problems, with no comparison against
random edits and no released code. It is cited here for how it separates
its data. It is no evidence that these rules improve skills.

## Considered and not built

| Idea | Why not |
|------|---------|
| Keep the best edit on any positive gain | The rule ADR-0041 replaced |
| Tighten the threshold with each try | Dividing 5% by the number of tries so far let up to 9% through. A bar strict enough for eight tries found a rise from 50% to 90% in 8% of trials with 12 tasks |
| Generate eight edits per round | Eight times the model runs, and the paper does not compare it with fewer |
| Cap the size of an edit | The paper caps its edits and does not test the cap |
| Contrast passing runs with failing ones | The paper suggests it to the editor and does not measure what it adds. The run log here holds no failing runs |

## Limits

- Task names are free text. A renamed task counts as new.
- A comparison nobody records stays invisible.
- Every comparison needs new tasks, and writing them costs time.
- The memory keeps 100 outcomes per skill. A task from before that can
  judge again.
- Three edits is the paper's number of rounds and was not tuned here.
- No skill has been judged with `--pairs` on real tasks yet.
