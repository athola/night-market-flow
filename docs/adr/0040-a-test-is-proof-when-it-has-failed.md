# ADR-0040: A Test Is Proof When It Has Failed

**Date**: 2026-12-27
**Status**: Accepted
**Deciders**: Night Market Flow maintainers
**Related**: ADR-0037 (verdict discipline), ADR-0039 (planted bugs),
`plugins/imbue/scripts/red_proof.py`,
`Skill(imbue:proof-of-work)` module `iron-law-enforcement`

## Context

The maintainer asked what a [Hacker News thread][hn] on working with AI
agents could improve here. The article behind it lists habits that wear a
user down: an agent that edits when it was asked a question, writes a
workaround and calls it a fix, and reports work it did not do. Commenters
disagreed on the cause. Many blamed the model, and the author saw these
failures with one model and was unsure about newer ones. The most
practical advice was to check with programs instead of more instructions.

[hn]: https://news.ycombinator.com/item?id=50373149

This repository already asks for a failing test first, and
`iron_law_audit.sh` reads commit order to check it. Order cannot show that
the test ever failed.

## Decision

`red_proof.py` runs a change's pytest tests twice in one scratch worktree,
on the old source and on the new.

1. **The verdict is per change.** One test that fails before and passes
   after is proof. A good change also adds controls that pass on both.
2. **No result is not a pass.** A run that judged nothing exits 2.
3. **No exemption by commit type.** A refactor declares its reason, and the
   reason stays in the output.
4. **The failure is printed.** The script cannot tell whether a test failed
   for the reason its name gives. A reader can.
5. **It advises.** `/imbue:justify` and `/sanctum:validate-pr` run it. No
   hook blocks on it, and egregore's verdict does not read it.

## What it found

It was run on 86 past commits that changed source and tests.

| Verdict | Commits |
|---------|---------|
| Proven | 67 |
| Never red | 3 |
| Inconclusive | 16 |

Two of the three never-red commits only removed code. The third,
`268ad320d`, had a test that could not see its own defect. It replaced
`os.scandir`, and `pathlib` keeps its own reference to that function, so
the slow walk it was written to forbid passed. It now uses an audit hook
and fails on the old walk.

In the 70 commits it could judge, 177 of 645 changed tests (27%) already
passed on the old code, and 44 commits had at least one. That is why the
verdict does not demand red from every test.

A clean environment exposed a second defect. A minister test passed only
when an earlier test had put leyline on `sys.path`. Run alone, it failed.

Of the inconclusive runs, 12 had no changed test function. In 3, pytest
rejected the plugin's own `--cov` option, because plain `uv run` did not
install `pytest-cov` there. The last, `7bc102f81`, never finished. It fixed
a parser that took exponential time, and its new test does not end on the
old code.

`74fa5ced8` shows why test projects are judged together. Its plugin tests
passed on the old code, and its proof was in the root suite.

## Considered and not built

Each idea was measured on this repository before it was dropped.

| Idea | Measurement |
|------|-------------|
| Flag an edit made in reply to a question | 102 prompts in this project's transcripts, 3 of them plain questions, none followed by an edit. Too few to measure |
| Flag an expected value changed in place | 60 hits in 298 commits. All followed the change the commit stated |
| Flag loosened validation in a diff | 1 hit, and it was false |
| Flag an alias kept after a rename | 12 hits, none real |
| Flag old names left after a rename | 5 of 20 renames, 1 real, already fixed |
| Flag deleted comments | 27 deletions in 12 commits, most of them deliberate |
| A new skill, command or hook | Two existing workflows needed a better check, and nothing needed a new entry point |

## Related research

- [2605.29442](https://arxiv.org/abs/2605.29442) studied 20,574 sessions.
  Inaccurate self-reports were 22.58% of misalignment episodes, and
  overreach the agent began itself was 10.20%.
- [2607.28887](https://arxiv.org/abs/2607.28887) estimates that 29.0% of
  patches that pass their tests guard around the fault and continue.
- [2605.07769](https://arxiv.org/abs/2605.07769) reports agents acting in
  35% to 65% of cases that needed no change.

None of these measured this check, and none gives a precision figure for
checks that read only a diff.

## Limits

- A test that hangs on the old code is reported as inconclusive, although
  the hang is the failure it was written for.
- The runner must install what the plugin's pytest options need. phantom
  keeps its tools in an extra and needs `uv run --extra dev pytest`.
- pytest only. Another runner needs the manual steps in
  `validate-pr-playbook`.
- A test that fails on old code because a new function is missing counts as
  proven. It shows little about what the test asserts.
- A change to a fixture, a helper or a constant needs `--tests`.
- A test that starts a script from the original checkout by absolute path
  is not detected.
- The sweep covers one repository, so the 27% may not hold elsewhere.
