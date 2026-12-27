# ADR-0035: Knowledge Is Measured Cold

**Date**: 2026-12-27
**Status**: Accepted
**Deciders**: Night Market Flow maintainers
**Related**: ADR-0033 (improvement is graded), `gauntlet:challenge`,
`imbue:assisted-mastery`, `imbue:proof-of-work`

## Context

The maintainer asked for a research-backed pass over the plugins, using
ideas from [Lacuna](https://github.com/lacuna-socratic/lacuna), a study
vault and Socratic tutor for medical exams. Its tutor skill is adapted
from Jane Street's
[socratic-tutor](https://github.com/janestreet/agent_skills). Lacuna
scores only first answers, gives a guess no credit, retests after a gap,
and lists untested topics apart from strong ones. It publishes no
evidence for its numbers and claims no effect on scores.

Gauntlet is the closest thing here, and reading it against Lacuna found
four defects:

1. **Nothing recorded an answer.** The challenge skill said "record
   result", and no command did. `answer_evaluator.py` printed a verdict
   and exited, so adaptive selection had almost no history to use.
2. **Untested was shown as 0.0%**, the same as failing everything.
3. **Two right answers in one sitting counted as mastery** in
   `gauntlet:onboard`.
4. **The book promised spaced repetition**, and selection had no notion
   of time.

## What the evidence says

A tome run (workflow `wf_70a35faf-4d9`: code, discourse, academic and
TRIZ channels) gathered the sources. A second agent then checked each
figure below against the paper or its abstract.

| Question | Finding | Decision |
|----------|---------|----------|
| Does a gap between retrievals matter? | Spaced over massed, g = 0.74 (Latimier et al., doi 10.1007/s10648-020-09572-8) | Only a pass 12 hours or more after the last exposure advances an entry |
| Do expanding intervals beat even ones? | No significant difference, g = 0.034 (same paper) | Two fixed intervals, 7 and 30 days. No scheduler library |
| Does quizzing transfer to new questions? | d = 0.40, 95% CI [0.31, 0.50], weakest for rearranged items (Pan & Rickard 2018, doi 10.1037/bul0000151) | A retest of a knowledge entry avoids the type it was last asked as |
| Does aided performance show knowledge? | Practice grades up 48%, exam grades down 17% after plain GPT-4 was removed (Bastani et al., PNAS 2025) | A hinted answer earns no credit |
| Does right-or-wrong scoring hide guessing? | Two models scored 22% and 24% right, with 26% and 75% wrong, because one abstained ([OpenAI](https://openai.com/index/why-language-models-hallucinate/)) | A guess earns no credit. "I don't know" is offered. Confidence is recorded |
| Is coverage a goal? | Low to moderate correlation with test effectiveness once suite size is controlled. Useful for finding gaps, not as a target (Inozemtseva & Holmes, ICSE 2014) | Untested is listed. No percent-known figure |

The language-model and test-coverage rows come from other fields. They
are analogies, and support the shape of a rule more than its value here.

## Decision

- `answer_evaluator.py --record` scores and records in one command, and
  `--gate` always records.
- The first answer to a challenge is scored. Retries are stored.
- Credit is withheld for a guess, a hint, or an unsupported reason.
- `gauntlet.retention` derives each entry's status from the history:
  `untested`, `open`, `retesting` or `holding`. Nothing derived is
  stored, so a changed rule applies to old answers too.
- A knowledge entry is not asked as the same type twice running. This
  covers entries only. Bank and graph challenges have no entry to vary,
  and an explicit `--type` overrides it.
- `/pr-review --interactive` probes use the same fields.
- For agents, `imbue:proof-of-work` asks for the first run to be
  reported apart from later ones, and for untested paths to be named.

## Considered and not built

| Idea | Why not |
|------|---------|
| Tag each miss with a cause and pick the remedy from it | Lacuna does this. The research run found little support for it, and the one tutoring study it surfaced could not be reopened to confirm |
| FSRS or SM-2 | They predict recall better over long card histories. A codebase quiz has few answers per entry, and the interval evidence above is null |
| Lacuna's 0, 3, 10 and 30 day ladder and its priority weights | Asserted there, tested nowhere we found |
| Retest an entry when its files change | Plausible and specific to code, but untested, and the commit gate has a 1.5 second budget. Worth its own change |
| A separate later exam, as Lacuna's "didn't transfer" state | Review probes are the natural one, but they are keyed by pull request and do not name a knowledge entry |

## Consequences

- Accuracy can fall for an existing developer, because retries stop
  counting. Old progress files load unchanged.
- In `progress_tracker.py --format json`, `accuracy` and the values in
  `by_category` are `null` when nothing was asked. They were `0.0`.
- The model judges whether a stated reason supports an answer. That is a
  judgment, and no test here covers its quality.
- Asking for reasons before scoring is supported in principle by
  research on self-explanation. The figure usually quoted could not be
  confirmed, so it is left out.
- **No one has measured whether this improves what developers retain
  about a codebase.** The calibration table and retest results are the
  data that would show it.
