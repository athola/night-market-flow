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

## First use on real instructions

`sanctum:commit-messages` was judged on past commits of this repository,
drawn at random. A small model got the skill and the diff as text and wrote
the message. A script checked the skill's own rules: format, a subject of
50 characters, lines of 72, banned words. Sizes and checks were written
down before each run. All p values in this section are one-sided.

| Comparison | Commits | Passed before | Passed after | Fixed | Broken | Verdict |
|------------|---------|---------------|--------------|-------|--------|---------|
| May version against the current one | 30 | 15 | 14 | 5 | 6 | unproven |
| Two drafts, on commits already used | 24 | 15 | 13 | 3 | 5 | unproven |
| Current against the first draft | 60 | 32 | 41 | 17 | 8 | unproven |
| The same, new commits | 120 | 60 | 76 | 34 | 18 | gain (p = 0.018) |
| The same, a larger model | 87 | 85 | 80 | 2 | 7 | unproven (p = 0.09 for a loss) |

The skill had grown from 328 to 811 words since May with no gain on this
check. The draft told the model to aim for 40 characters and to break lines
after about ten words.

**The draft was withdrawn from the skill.** The first four rows used the
small model because `commit-agent` pins it and was taken to load this
skill. It does not. It has its own copy of the rules, and the skill runs on
whatever model the session uses. The larger model already followed the old
text. All seven messages it broke had a line of 73 characters. The mistake
cost four comparisons, and one search for the callers would have
prevented it.

**The advice shipped where the small model runs.** The same two lines were
put into `commit-agent.md` and judged on 200 commits that no earlier row
had used, at the agent's own model and effort. The check was the agent's
own rules: format, subject and line length.

| Comparison | Commits | Passed before | Passed after | Fixed | Broken | Verdict |
|------------|---------|---------------|--------------|-------|--------|---------|
| `commit-agent` with and without the advice | 200 | 43 | 104 | 76 | 15 | gain (p < 0.001) |

Subject length was fixed 77 times and broken 18, line length 41 and 10.
Bodies stayed as long (a median of 61 words against 63). About 14% of
replies in both versions opened with a remark about missing file access,
which comes from the test prompt and counts as a format failure. This run
was started twice. The output of the first start was never read, and its
files were lost when the machine restarted, so whether it finished is
unknown. The second start used the same commits and is the only one whose
results were seen.

Three lessons came out of the earlier rows:

- **The check can be wrong.** The third row first read as a gain. The check
  had counted any mention of "Claude Code" as an AI signature, and without
  that error p was 0.054. New commits had to settle it.
- **Parts of one trial mislead.** The third row suggested that only the
  line-length advice worked. The fourth said the opposite: subject length
  27 fixed and 11 broken, line length 13 and 13.
- **Single results are noisy.** The fourth row was repeated on the same
  commits: 59 passed before and 79 after. The unchanged skill flipped 43 of
  120 results between the two runs. Of the 18 commits the draft broke, 3
  broke in both.

All runs together cost about $3.25 of model use, $2.39 of it on the larger
model.

## Evidence against a strict test

[Hu and Tang][curse] is the strongest case against this ADR. Qwen models
rewrote their own instructions over 20 rounds of four edits, with every
kept version also scored on 600 held-out items.

- Over whole runs no acceptance rule beat keeping any measured gain. A test
  at 5% on 16 items gave up 7.4 and 12.3 points on TREC, because it seldom
  accepts anything.
- The same test rarely accepted a harmful edit: 5 of 28 at 64 items,
  against 34 of 111 for keeping any gain (summed from its Table 3).
- Those runs began from a one-sentence instruction, where a first rewrite
  often helps. Restarted from a competent instruction on TREC, 5% of
  rewrites improved it and the mean effect was a loss of 14 points.

[curse]: https://arxiv.org/abs/2610.09239

The skills here are the second case: written already, edited a few times
and then used by other people. A missed gain costs one edit. A harmful one
ships. The test stays, and the price is real. It will miss small gains
unless a comparison has around a hundred tasks.

A loop's own score also flatters it. With 16 items the final score was 13
to 20 points above held-out accuracy. Scoring only the first and the last
version on 64 unused items removed that bias, with a typical error near 6
points. `skill-improver` now asks for that check after a series of edits.
The May comparison above is one: two and a half times the words and no
gain.

## What the other papers add

All were read in full. The first two disagree with Hu and Tang.

- [Darzi and Demir][double] start from a working agent, as the skills here
  do. Over 15 steps with eight edits each, keeping the best gain above a
  small margin ended between 1.8 points below and 1.0 above the starting
  agent. Fewer than half of the edits it kept helped. Requiring both halves
  of the tasks to pick the same edit gained 4.8 to 9.2 points, in 12 runs
  on each of four settings.
- [SAGE][sage] uses this ADR's paired test and also counts a broken task
  more heavily than a fixed one. It ended highest in 20 of 20 settings. It
  gives no run counts, spread or penalty value. With a broken task counted
  twice, the 120-commit gain above would have been rejected and the
  200-commit one kept.
- [PACE][pace] compares keeping any gain with a paired test. Of the edits
  kept, 30 to 42% and 0% were false. Its own test can stop early and did no
  better than the fixed-size one in the main comparison.
- [Parallel GEPA][gepa] reports that batches of proposals beat single ones,
  by 3.2 and 11 points. Those are the best of eight settings, chosen on the
  test set, with no repeated runs reported. The first is about 5 problems
  of 168.
- [SWE-Skills-Bench][ssb] ran 98 public skills with and without the skill.
  Pass rates moved from 76.6% to 76.9%, and 92 skills showed no effect. It
  labels 4 helpful and 2 harmful, and chance alone would give up to 5 such
  labels. Effects barely carried over between setups (correlation -0.11 to
  0.21), so `skill-improver` now says to find out which model runs the
  skill and judge with that one.
- [TAME][tame] shows what comparing only with the previous version misses.
  Each edit may lose a little on one kind of task, and the losses add up
  while the average rises. With no check per kind, one kind fell more than
  20 points at some stage in 13 of 30 runs, and in none of 30 when each
  kind was held near its starting or best level. Checking against the
  previous version also lost none in 15 real runs. Its failure there is
  shown only in simulation. `skill-improver` now keeps one starting version
  for its check after every three edits and counts each kind of task.
- [REUSE][reuse] lets one set of tasks judge every edit. The editor learns
  only yes or no, and the bar rises with each try and each kept edit. In 60
  runs it kept 274 edits, none of them false, against 146 false of 816 for
  keeping the best gain. Final scores were equal, which agrees with Hu and
  Tang. An uncorrected paired test on the same reused tasks was false in 7
  of 436. Its editor also got different feedback and a first screen on
  other data, so the comparison is not of the rule alone. It used 2,000 and
  10,000 tasks.
- [Truong and Otmakhova][breadth] ask whether a new draft should build on
  the last one. On the four tasks used to argue for doing so, it added 0.01
  to 0.02 on a scale of 0 to 1. It added 0.16 to 0.25 on three tasks where
  one fix uncovers the next problem. On the two of those tested further,
  the gain was gone once both sides saw the same past feedback. Ten runs
  per setting, and that last check used one pair of models.
  `skill-improver` now drafts from every repeated failure collected so far,
  and does not say which version to start from.

[breadth]: https://arxiv.org/abs/2612.11786
[reuse]: https://arxiv.org/abs/2609.33180
[tame]: https://arxiv.org/abs/2611.40416
[double]: https://arxiv.org/abs/2612.35155
[sage]: https://arxiv.org/abs/2609.36043
[pace]: https://arxiv.org/abs/2606.08106
[gepa]: https://arxiv.org/abs/2610.36774
[ssb]: https://arxiv.org/abs/2603.15401

## Several drafts on one set of tasks

The two-halves rule fits the paired test: when both halves pick the same
draft, test it on all the tasks. Simulated with the noise measured above,
from a 50% pass rate:

| Tasks | Case | Best draft, same tasks | Pick on half, test on half | Both halves agree |
|-------|------|------|------|------|
| 60 | 8 drafts, none better (false gains) | 9.7% | 1.3% | 2.2% |
| 120 | 8 drafts, none better (false gains) | 10.5% | 1.2% | 2.4% |
| 60 | 1 of 4 is 20 points better (found) | 60% | 25% | 51% |
| 120 | 1 of 4 is 20 points better (found) | 92% | 60% | 89% |
| 120 | 2 of 4 are better (found) | 96% | 56% | 53% |

False gains stayed under 3% in every case tried, including pools with
harmful drafts. The last row is its weak spot: two good drafts split the
vote. `skill-improver` now describes the rule. It has not been used on a
real skill.

## Considered and not built

| Idea | Why not |
|------|---------|
| Keep the best edit on any positive gain | The rule ADR-0041 replaced. |
| Tighten the threshold with each try | Dividing 5% by the number of tries so far let up to 9% through. A bar strict enough for eight tries found a rise from 50% to 90% in 8% of trials with 12 tasks |
| Always generate eight edits per round | [Hu and Tang][curse] split 256 evaluations a round into 1 to 16 edits and found no difference beyond the spread between runs. Choosing on one half and confirming on the other ended 1.6 points below keeping any gain (p = 0.19). The one real screen here separated nothing. Several drafts are allowed under the two-halves rule and not required |
| Cap the size of an edit | The paper caps its edits and does not test the cap. [SkillOpt][opt] does, by number of edits: 1.8 to 4.0 points better than no cap. Its two tables give the same capped setting 61.3 and 56.5 on one benchmark, a gap larger than that gain |
| Count a broken task more than a fixed one | SAGE gives no value for the penalty, and most breaks measured here were noise |
| Block an edit when any one kind of task gets worse | TAME's bound needs far more tasks than a skill has: at 100 per kind its certified rule accepted 1 edit in 18,000 runs. The counts are reported and a person decides |
| Reuse one task set and raise the bar, as REUSE does | The editor may learn only yes or no, and the script here names the broken tasks. At 120 tasks and the disagreement measured above, a 13-point gain is found 66% of the time on new tasks. With REUSE's bar, spending its whole error budget on the test where the paper spends half, that is 42% for the first edit and 17% for a second after one was kept. At 480 it is 98% and 91%, so it suits a skill with a large sealed set |
| Stop a comparison early, as PACE does | For a 20-point gain it needed 57 tasks on average where the fixed test used 120, and found it about as often. The 120-commit gain here would not have reached its bar (3.7 of 20). Worth another look for skills whose tasks are written by hand |
| Contrast passing runs with failing ones | The paper suggests it to the editor and does not measure what it adds. The run log here holds no failing runs |

[opt]: https://arxiv.org/abs/2605.23904

## Limits

- Task names are free text. A renamed task counts as new. A commit hash
  is a name with nothing to rename, and the script cannot check that one
  was used.
- A comparison nobody records stays invisible.
- Every comparison needs new tasks. Past commits supply them for skills
  that work on changes. Other skills still need them written.
- The memory keeps 100 outcomes per skill. A task from before that can
  judge again.
- Three edits is the paper's number of rounds and was not tuned here.
- When two halves pick different drafts, no `--pairs` record exists and the
  script never learns that those tasks were used.
- The two-halves rule, the counts per kind, the fixed starting version and
  drafting from past failures have not been tried on a real skill.
- The gain in `commit-agent` holds for one small model, one repository and a
  check of format and length. The agent got the diff as text and had no
  tools. Whether the messages are true was not checked.
