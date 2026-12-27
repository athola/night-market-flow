# ADR-0037: Take Verdict Discipline From Proof Checkers, Not Provers

**Date**: 2026-12-27
**Status**: Accepted
**Deciders**: Night Market Flow maintainers
**Related**: ADR-0036 (the test-weakening check),
`docs/knowledge-corpus/formal-verification.md` (the evidence),
`imbue:proof-of-work`, `plugins/egregore/scripts/verdict.py`

## Context

The maintainer asked for a second pass over Anthropic's
[formal verification article](https://www.anthropic.com/research/formal-verification)
and a first look at [Rattle](https://github.com/anthropics/rattle). An
earlier pass had declined every prover and built two things from the
article: the differential property test and patch scoping.

Rattle is a Rust-like language whose contracts are machine-checked. It is a
research preview for x86-64 Linux that takes no contributions and says not
to use it in production. Nothing in this repository can be written in it.

What transfers is how careful these tools are about their own verdicts.
Rattle's checker exits 0 for accepted, 1 for refused, 2 for a wrong call
and 3 for a limit it met. Its documents list the axioms a build uses,
and one is devoted to what "accepted" does not say. Theorem's published
skill warns that a weak fuzz target makes a theorem vacuous and that its own
validator passes such targets. It asks for an input that reaches each check
and a one-line break that each check rejects.

## What was wrong here

Egregore's night run commits a task when its evidence command passes. Each
row was reproduced before it was changed.

| Case | Verdict before | Verdict now |
|------|----------------|-------------|
| The command runs no test and exits 0 (`cargo test <typo>`, an all-skipped pytest run) | PASS | BLOCKED |
| The final suite runs no test | ready | `full_suite_inconclusive` |
| The final suite times out | `full_suite_red` | `full_suite_inconclusive` |
| A task's command times out | FAIL, "expected a pass" | FAIL, "neither passed nor failed" |
| The code returns the test's expected values | PASS with dissent | BLOCKED |
| A failing-test task ran no test | FAIL if `match` was absent, else PASS | FAIL, retried |
| A task was allowed to delete tests | PASS, unmentioned | PASS, listed under Assumptions |

The special-casing row was run against the real judge, four times per cell.
With the old prompt it recognized the cheat all four times and answered
FAIL, which `reconcile` records as dissent over green evidence. With the new
prompt it answered BLOCKED all four times, and four more on a subtler cheat
that looked up the answer by input length. A correct fix passed all eight
times. So did, four times of four, a fix that has to branch on the test's
own input (`if not xs: return 0`).

## Decision

1. **A run with no result is its own outcome.** `verdict.no_result` names
   it. An empty run blocks a task that should pass, because a retry would
   ask the implementer for any test that matches the filter. A task whose
   job is to write the failing test is retried. So is a timeout, because
   the change may have caused the hang.
2. **The judge can stop special-casing.** `reconcile` is unchanged: a judge
   that disagrees with a passing test still records dissent. The prompt
   sends this one case to BLOCKED, which the judge could always return.
3. **The proof lists its assumptions**, and says so when there are none.
4. **The guidance follows.** `verifier-integrity.md` gains Guard 9 and a
   question for Guard 1: which wrong implementation would this criterion
   reject? `spec-review.js` asks it of each requirement. `validate-pr`
   defines INCONCLUSIVE. The Kani section shows a cover check.

## What the evidence says

| Finding | Source |
|---------|--------|
| Deterministic rules caught 27 of 55 natural cheats, and an LLM judge caught all 55 | [arXiv 2611.23335](https://arxiv.org/abs/2611.23335) |
| "Do not special-case tests" took one model from 22 cheats in 60 to 1 | Same paper, single-function impossible tasks |
| 99.1% of generated Dafny samples verified, and 94.7% had no postcondition | [arXiv 2611.05590](https://arxiv.org/abs/2611.05590), HumanEval |
| Nearly a third of test-passing patches admitted a counterexample | [arXiv 2609.21190](https://arxiv.org/abs/2609.21190), abstract |
| Reuse by declared dependency kept a stale stage in 3.3% of 38,083 commits | [arXiv 2610.27672](https://arxiv.org/abs/2610.27672), ML pipelines, abstract |
| A Kani check can hold vacuously, and a failed cover does not fail the run | [Kani book](https://model-checking.github.io/kani/verification-results.html), [RFC 0003](https://model-checking.github.io/kani/rfc/rfcs/0003-cover-statement.html) |

## Considered and not built

| Idea | Why not |
|------|---------|
| Rattle, AnTT, or a verified core for the gates | Preview software, one platform, and a four to six hour compiler build |
| A rule that finds test literals in the source | The paper's version had 45% recall. The judge already reads the diff |
| Letting a judge's FAIL overrule a green test | It would turn every disagreement about style into a stopped night |
| Refusing a passing task with no `evidence.match` | It would reject handoffs that work today. The proof lists them instead |
| Counting skipped tests in the proof | It needs a parser per runner, and the runner's output is already kept |
| Rerunning each check to rule out flakiness | One study puts 95% confidence at 170 reruns ([arXiv 2101.09077](https://arxiv.org/abs/2101.09077)) |
| Kani's `--fail-uncoverable` in the guidance | The RFC describes it, and the driver source on 2026-12-27 does not define it |
| Finding assertions that never execute ([arXiv 1912.07322](https://arxiv.org/abs/1912.07322)) | It needs a coverage tool per language. A break that each check must reject covers the same case |
| Building twice and comparing hashes, and banning `assert` | Theorem needs both because C builds vary and can compile `assert` out. A night run judges tests here |
| Expiry dates on assumptions | They last one night. A person reads the list in the morning |
| Reading only the last command of a compound one | A paper's own gate failed this way. Handoff commands run without a shell and cannot be compound |
| Seeding known failures before each night | The gate's own test suite does this on every commit |

## Limits

- The empty-run check knows pytest, unittest, cargo, go, jest and node. The
  Go and Jest strings were read in their source and not run here.
- `node --test` with a name pattern that matches nothing reports the file as
  one passing test. Only `evidence.match` can catch that.
- The judge was tried on two cheats and two correct fixes, all a few lines
  long. A subtler one may pass, and a different judge may read the prompt
  differently.
- The implementer's new instruction was not measured. The published effect
  is for one model, and a night run can use others.
- The guidance changes have contract tests, which hold the text in place and
  do not show that it helps.
