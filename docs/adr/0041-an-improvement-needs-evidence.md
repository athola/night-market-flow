# ADR-0041: An Improvement Needs Evidence

**Date**: 2026-12-27
**Status**: Accepted
**Deciders**: Night Market Flow maintainers
**Related**: ADR-0006 (self-adapting skill health), ADR-0040 (red proof),
`plugins/abstract/src/abstract/evidence.py`,
`plugins/abstract/scripts/record_skill_improvement.py`

## Context

The maintainer asked what recent work on recursive self-improvement could
add here: the [RSIFlow paper][rsiflow], the [GEAR framework][gear], and
three reading lists ([lobehub][l1], [natnew][l2], [jiangz20][l3]). The
`abstract` plugin already has such a loop. It flags a skill that fails,
records an edit, watches the next 10 runs, and remembers what worked.

[rsiflow]: https://arxiv.org/abs/2610.21791
[gear]: https://github.com/rsi-gear/gear
[l1]: https://github.com/lobehub/awesome-rsi
[l2]: https://github.com/natnew/awesome-recursive-self-improvement
[l3]: https://github.com/jiangz20/Awesome-MARSI

The loop called an edit better when its worst stretch of runs looked better
than the stretch before it. A skill is flagged during a bad stretch, and
the next runs are usually ordinary. An edit that did nothing therefore
looked like a repair. The memory then recorded it as a strategy that works.

## Decision

1. **The verdict comes from an exact test.** `evidence.py` compares pass counts: the 20
   runs before the edit and the 10 after it. It accepts a 5% chance of a
   false verdict in each direction.
2. **Unproven is a third answer.** A gain promotes the edit. A loss goes to
   a person. Anything else is `unproven`, and the skill returns to normal
   monitoring.
3. **The memory stores the verdict and the counts.** Outcomes saved before
   this change have no verdict and count for nothing.
4. **Trend findings need the same support.** The delta lens reports a
   change in success rate only when the run counts back it.
5. **The recorder says when the log cannot help**, and `--pairs` offers
   another way: the same tasks run with both versions. Tasks the edit was
   written from do not count, and every task it broke is named.

## What it found here

The table replays the loop's own flagging and window code on simulated
skills, 2,000 edits per row.

| True pass rate, before and after | Old rule promoted | Gain | Loss | Unproven |
|----------------------------------|-------------------|------|------|----------|
| 50%, 50% (no effect) | 44% | 2.2% | 1.8% | 96.0% |
| 70%, 70% (no effect) | 45% | 1.1% | 1.7% | 97.2% |
| 90%, 90% (no effect) | 74% | 0.2% | 0.0% | 99.8% |
| 95%, 95% (no effect) | 91% | 0.0% | 0.0% | 100.0% |
| 90%, 80% (worse) | 47% | 0.0% | 1.5% | 98.6% |
| 90%, 50% (much worse) | 9% | 0.0% | 44.8% | 55.2% |
| 50%, 90% (much better) | 95% | 58.4% | 0.0% | 41.6% |

On the maintainer's machine the run log held 373 runs of 71 skills, and
every one was a success. The log records whether a skill loaded. No edit
can be shown to improve on that, which is why the paired route exists. The
loop had never recorded an outcome there. No false one needs removing.

Discussion #1373 announced that a skill's success rate rose from 0% to
100%. The skill had run once in the later period.

## What the research says

Each line was read from the paper's own abstract.

- [Onus](https://arxiv.org/abs/2612.21080): keeping the better score
  accepted pure noise in 30% of comparisons, and 58% for the best of eight.
  Its rule confirmed 1 of 12 reported gains.
- [Lucky Runs or Real Lessons?](https://arxiv.org/abs/2612.32088): three
  runs of one agent on the same 100 questions differed by 7.7 points.
  Judging an edit on one run lowered test accuracy by up to 4.2 points.
- [The Winner's Curse](https://arxiv.org/abs/2612.35155): picking the best
  of several edits overstated the gain by 3.9 to 4.4 points per step.
- [Feedback-free rewriting](https://arxiv.org/abs/2611.25534): skills
  rewritten for 30 rounds with no task to check them lost 15 points on
  average. `skill-improver` used to suggest a lower threshold when it found
  nothing to fix. It now says to leave the skills alone.
- [Improving the Improver](https://arxiv.org/abs/2612.14010): gains from
  evolving the improver changed from round to round and did not add up.

RSIFlow accepts the first edit with any positive gain. It measures that
gain on a large batch of shared tasks. This loop has 10 runs of unrelated
work. The same rule would be wrong here.

## Considered and not built

| Idea | Why not |
|------|---------|
| Automatic edits to the improvement rules themselves | Gains did not add up in the study above, and this loop has no recorded outcome to learn from |
| Edit skills automatically | An edit needs a paired comparison first, and that costs model runs a person should agree to |
| Keep a window open until it can decide | Only 8 of 71 skills had 10 runs or more. Most windows would never close |
| Compare with the whole history | It caught 66% of large drops where 20 runs caught 44%, and it mixes runs of older versions |
| A new skill, command or hook | The existing recorder and agent needed a better rule |

## Limits

- The test misses small effects. A skill that falls from 90% to 80% is
  almost always reported as unproven.
- Five changed tasks, all gained, is the smallest paired gain accepted.
- The test alone does not correct for trying several edits. ADR-0042 lets a
  task judge a skill only once.
- `seen` is declared by whoever writes the file. The recorder checks only
  whether an earlier comparison used the task (ADR-0042).
- `--pairs` is tested with made-up results. No skill has been compared with
  it yet.
- Three flags can come from one bad stretch, because each run judges the
  same recent history again. This stays, because a flag only asks for a
  look.
- `PerformanceTracker` still reports a trend as a plain difference of
  averages. It needs 10 closed windows for one skill, and none exist.
- The simulation treats runs as independent. Real failures cluster.
