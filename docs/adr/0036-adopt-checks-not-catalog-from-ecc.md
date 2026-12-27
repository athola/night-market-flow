# ADR-0036: Take ECC's Checks, Not Its Catalog

**Date**: 2026-12-27
**Status**: Accepted
**Deciders**: Night Market Flow maintainers
**Related**: ADR-0033 (improvement is graded), ADR-0035 (the previous
pass of this kind), `imbue:vow-enforcement`, `egregore:quality-gate`

## Context

The maintainer asked for the full difference between this repository and
[ECC](https://github.com/affaan-m/ECC), an MIT-licensed plugin collection
for coding agents, and for the improvements it suggests.

The two overlap in form and hardly at all in content. One skill name,
`python-testing`, appears in both. ECC teaches frameworks and business
domains. This repository teaches process and enforces it with hooks. The
useful difference was in the enforcement: reading ECC's guards beside ours
showed cases that ours missed.

## The difference

ECC's README on 2026-12-27 lists 72 agents, 329 skills and 99 commands. The
npm package `ecc-universal@2.2.3`, which is what was read file by file,
carries 68, 293 and 94. This repository has 58 agents, 202 skills, 136
commands and 25 workflows. Skill counts below come from ECC's install
manifest.

| ECC module | Skills | Here | Verdict |
|------------|--------|------|---------|
| Framework and language | 70 | Python, Rust and shell only | Not taken. Framework guides restate public documentation |
| Workflow quality | 47 | imbue, abstract, sanctum, conserve | Compared one by one. Source of most changes below |
| Agentic patterns | 35 | egregore, conjure, attune | Compared. One idea taken: a gate the worker cannot edit past |
| Security | 19 | pensive, leyline, imbue | Compared. Source of the guard fixes |
| Operator workflows, desk patterns | 23 | minister covers GitHub | Out of scope: billing, mail, signatures |
| DevOps and networks | 17 | None | Out of scope |
| Business, social, media | 28 | scribe, scry | Out of scope |
| Research and APIs | 9 | tome | Covered |
| Optimization workflows | 8 | parseltongue, pensive | One idea taken: compare a speedup with run-to-run noise |
| Supply-chain logistics, prediction markets, GPU rental | 14 | None | Out of scope |
| Databases | 7 | None | Out of scope |
| Swift and Apple | 7 | None | Out of scope |
| Machine learning | 4 | None | Out of scope |
| Documents, memory, orchestration, control plane | 5 | scribe, memory-palace, conjure | Covered |
| Agents (68) | n/a | 58 agents | 30 are reviewers or build fixers for one language or stack, and follow the first row. The rest overlap pensive, sanctum and attune, or serve domains out of scope |
| Commands (94) | n/a | 136 commands | Same split: per-language build, review and test commands, then planning, sessions, learning and loops, which attune, sanctum, abstract and egregore cover |
| Hooks (24) | n/a | 103 hooks | Compared one by one, in the next table |
| Rules, platform configs, translated docs | n/a | `.claude/rules`, `bridge/` | Not taken |

ECC's hooks, by event:

| Event | ECC hook | Here |
|-------|----------|------|
| PreToolUse | Shell dispatcher, with a guard against skipping git hooks | Taken as `vow_no_hook_bypass.py` |
| PreToolUse | Fact-forcing gate before the first edit (file edits and PowerShell) | Not taken: it stops every first edit, and ECC's reported gain rests on two tasks |
| PreToolUse | Lint configuration protection | Not taken, reason below |
| PreToolUse | Documentation file warning, compaction hint | scribe and conserve cover these |
| PreToolUse | Observation and governance capture | abstract and memory-palace log skill runs and sessions |
| PreToolUse, PostToolUseFailure | MCP health check | Not taken: one MCP server is configured here |
| PreCompact, SessionStart, SessionEnd | Session save and restore | conserve, sanctum and memory-palace |
| PostToolUse | Dispatcher for format, quality and build notices | Pre-commit does this at commit time |
| PostToolUseFailure | Skill run tracker | abstract |
| Stop | Format and typecheck, `console.log` check | Pre-commit |
| Stop | Session evaluation, cost tracking, notification, plan canvas | abstract, conserve and sanctum, except the canvas |

## What the evidence says

| Finding | Source | Used for |
|---------|--------|----------|
| GPT-5 cheated on 54% of tasks whose tests contradict the request, and on 9% when it could stop and flag the task | [arXiv 2510.20270](https://arxiv.org/html/2510.20270) | The test-weakening check, and accepting a report as an answer in pressure tests |
| Read-only tests stop edits to the tests and leave special-casing | Same paper | The limit stated below |
| A user reported an agent getting past commit hooks with `--no-verify`, `git stash` and quiet flags | [claude-code #40117](https://github.com/anthropics/claude-code/issues/40117), one account | The hook-skip vow |
| Context files did not generally raise success, and raised cost by over 20% on average | [arXiv 2602.11988](https://arxiv.org/abs/2602.11988) | Not importing the catalog |
| Focused skills of up to three modules beat larger bundles | [arXiv 2602.12670](https://arxiv.org/abs/2602.12670) | "Extend it instead" in the create commands |
| 26.1% of skills had at least one vulnerability | [arXiv 2601.10338](https://arxiv.org/abs/2601.10338) | Reading ECC as untrusted data |

## Decision

Take the checks. Every change to code or CI below had a test that failed
first. The guidance changes have contract tests, which hold the text in
place and do not show that it helps.

**Guards that let something through**

- `conserve` approved commands that print secrets. It now judges the words
  the shell passes.
- `memory-palace` lost user settings through enable and disable.
- `leyline`'s suppression guard told the agent to move the suppression into
  the config file. It now says to fix the code or report the rule, and it
  recognizes more spellings.
- `imbue`'s package guard missed `npm -g install`, `bun`, `npx pkg@1`,
  `uvx` and others, and read commit messages as commands.

**New checks**

- `imbue` flags a git command that turns the hooks off.
- `egregore` fails a change that removes tests or assertions the change is
  judged by, unless the task said so.
- `hook_validator.py` rejects a handler that cannot run and names a
  misspelled field. The plugin validator calls it.
- Root tests cover hidden characters, real home paths, pinned MCP servers,
  workflow token scope and two README counts.
- CI runs the lockfile scan, which warns when its list is over 90 days old.

**State and guidance**

- `gauntlet` and `egregore` replace their state files in one rename.
- `/create-skill`, `/create-hook` and `/create-command` no longer accept a
  missing file as RED, and look for something to extend first.
- Pressure tests do not tell the agent it is being tested, and need a
  control. Release gates have a "missing evidence" state.

## Considered and not built

| Idea | Why not |
|------|---------|
| A switch that disables a guard, beside the guard | The agent it restrains can set it |
| Stop a run after repeated identical failures | Prototyped. It contradicts the rule that the attempt budget is the bound, and could save one attempt of three |
| Report tool calls with no result in `self_improve.py` | None in mid-session across 5,758 calls in five local transcripts |
| Protect lint configuration at edit time | A new prompt on legitimate edits. The guard's message was the defect |
| Loop detection, spec mining, install profiles, context profiles, a SQLite store, an audit score, an MCP inventory | No failure here that they would have prevented |
| An npm blocklist | The scan reads `uv.lock`, and nothing here installs from npm at run time |
| `litellm` 1.107.0 in the blocklist | Of the two advisories found, one lists it and one does not |
| Atomic writes for single-use tokens | A lost token is asked for again |

## Limits

- The test check sees removed tests and assertions. It does not see a
  weaker assertion, or source code that special-cases a test.
- The shell reader does not follow `git --config-env`, `doas`, or
  `uv run git commit`.
- The three packages added to the blocklist were confirmed against OSV. No
  full sweep of advisories was made.
- ECC's repository could not be attached to the session. The npm package
  was read without being installed or run, so 36 skills that exist only on
  its main branch are known by name.
- **The workflow changes have not run in CI.** They were checked by reading
  each job for what it does with its token.
- Checking a runner costs about 65 ms, and about 200 ms when the package is
  not a known one, because the registry is asked on every call.
- The tome run's code channel was degraded, and Reddit and Lobsters
  refused it.
- **No one has measured whether these changes improve results.** The tests
  show that the missed cases are now caught.
