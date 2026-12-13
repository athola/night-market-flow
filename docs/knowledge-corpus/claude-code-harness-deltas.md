---
id: claude-code-harness-deltas
title: Claude Code Harness Deltas Affecting Plugin Authors
maturity: growing
importance_score: 71
routing_type: both
tags:
  - claude-code
  - harness
  - hooks
  - permissions
  - plugins
  - migration
sources:
  - https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md
related_artifacts:
  - .claude/skills/claude-code-plugin-reference/SKILL.md
  - .claude/upstream-baseline.json
  - .claude/skills/night-market-model-and-harness-updates/SKILL.md
last_updated: 2026-12-13
---

## Synopsis

Most harness releases add capability nobody has to act on. A few change
the meaning of syntax already written down, and those are the ones that
break plugins quietly. This entry keeps the second kind, drawn from the
2.1.80 to 2.1.346 range.

Covers 2.1.80 through 2.1.346, with the 2.1.221 to 2.1.346 rows added on
2026-12-13. Later ranges append here rather than starting a new entry,
so the accumulated list stays in one place.

## Changes that alter existing syntax

These reinterpret something already written. A plugin can keep working
by accident and fail later.

| Version | Change | Consequence |
|---------|--------|-------------|
| 2.1.345 | Auto mode ignores approvals from skill, command, and agent hooks | Settings and plugin hooks still approve. Frontmatter hooks here only log, so nothing in this repo lost an approval |
| 2.1.340 | Skills, commands, and agents with frontmatter over 64 KB stop loading | `/status` names the file. No error appears in the session |
| 2.1.330 | A skill's `model` setting stays with the skill | Subagents, forks, compaction, and `/recap` run on the session model, except under `context: fork` |
| 2.1.317 | A subagent on a different model uses that model's effort | It takes the model's saved level or default, not the session's |
| 2.1.300 | Hook `updatedInput` validated like Claude's own input | Unknown keys are dropped, and input the tool rejects denies the call |
| 2.1.299 | `UserPromptSubmit` runs before a skill or command expands | A blocking hook also stops the skill's embedded shell commands |
| 2.1.280 | Effort saved before per-model `/effort` skips new models | Opus 5.5 and later start at their own default effort |
| 2.1.271 | `medium` workflow guideline lowered from 15 to 10 agents | Pro plans default to `small` |
| 2.1.267 | `effort:` frontmatter honored on Opus 4.7, Opus 4.8, and Fable 5 | A pin that did nothing on those models now applies |
| 2.1.259 | `model:` frontmatter on commands and skills honored interactively | A pin that did nothing in a terminal session now applies |
| 2.1.251 | `CLAUDE_CODE_SUBAGENT_MODEL` became a default | Agent `model:` and a per-spawn model now win over it. 2.1.257 adds `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` for the old behavior |
| 2.1.214 | Hook `if:` single-segment `dir/**` matches only `<cwd>/dir` | A hook meant to fire at any depth needs `**/dir/**` |
| 2.1.213 | `Write(path)`, `NotebookEdit(path)`, `Glob(path)` permission rules warn | Only `Edit(path)` and `Read(path)` are consulted by file checks |
| 2.1.212 | `SessionStart` reports source `"fork"` | A hook branching on `source` takes the resume path for forks |
| 2.1.212 | Task tool `mode` parameter deprecated and ignored | Subagents inherit the parent's permission mode |
| 2.1.207 | Plugin option values ignored in project `.claude/settings.json` | Only user, `--settings`, and managed settings are honored |
| 2.1.206 | Agent names containing `:` rejected | The colon is reserved for plugin namespacing |

The 2.1.251, 2.1.259, and 2.1.267 rows share one hazard: frontmatter that
had been inert started to take effect. A `model:` or `effort:` pin
written long ago and never exercised now changes which model runs and
how hard it thinks. `scripts/check_agent_model_matrix.py` is the check
that every agent pin is deliberate.

The `if:` change is the sharpest, because `deny` and `ask` permission
rules kept their any-depth behavior. The two syntaxes no longer agree,
so copying a pattern from one to the other silently changes its scope.

The permission-rule warning is worth stating plainly: a `Write(path)`
allow rule is not wrong syntax, it is inert. It parses, it loads, and it
never matches. That is the worst failure mode available to a permission
rule, because the author believes access was granted.

## Removals

| Version | Removed |
|---------|---------|
| 2.1.323 | `subagentStatusLine` setting. Files holding the key still load |
| 2.1.323 | Plugin `agent` setting deprecated. It still applies and warns at startup and in `claude plugin validate` |
| 2.1.316 | Opus 4.8 fast mode deprecated 2026-10-30, removal set for 2026-11-30 |
| 2.1.277 | `TaskOutput` tool, with `taskOutputMaxChars` and `TASK_MAX_OUTPUT_LENGTH`. Read the task's output file instead |
| 2.1.222 | Ultraplan |
| 2.1.205 | `/agents` wizard. Edit `.claude/agents/` directly |
| 2.1.183 | `TeamCreate` and `TeamDelete` tools |

## Additions worth knowing about

| Version | Addition |
|---------|----------|
| 2.1.345 | Tool, permission, and Stop hooks receive `model` and `context_window.context_window_size` |
| 2.1.345 | Messages flagged as cryptanalysis switch Fable 5.2 to Fable 5.1 and Opus 5.5 to Opus 5 |
| 2.1.335 | `Interrupt` hook, says whether a person, a session, or the system stopped the turn |
| 2.1.332 | `PreSkillShellCommand` hook, refuses a skill's inline shell commands as it loads |
| 2.1.323 | `engines["claude-code"]` in `plugin.json`. A plugin outside its range is not installed or loaded |
| 2.1.316 | `CLAUDE_CODE_SUBAGENT_EFFORT` sets subagent effort when nothing else names one |
| 2.1.296 | `autoCompactWindow` in agent frontmatter. Since 2.1.312 it lowers the window and never raises it |
| 2.1.280 to 2.1.321 | Aliases move: `opus` to Opus 5.5, `sonnet` to Sonnet 5.5, `haiku` to Haiku 5.5, `fable` to Fable 5.2 |
| 2.1.271 | `omitClaudeMd` in agent frontmatter, runs a subagent without user and project CLAUDE.md |
| 2.1.251 | `PreModelSwitch` and `PostModelSwitch` hooks |
| 2.1.248 | `experimental.cacheTtl` in agent frontmatter, `"5m"` or `"1h"` |
| 2.1.220 | `DirectoryAdded` hook, fires on `/add-dir` mid-session |
| 2.1.218 | `Notification` hook for background agent events |
| 2.1.220 | Subagents nest to depth 3 by default, was 1 |
| 2.1.217 | Skills with `context: fork` run in background. Opt out with `background: false` |
| 2.1.217 | Frontmatter booleans accept `yes`/`no`/`on`/`off`/`1`/`0` |
| 2.1.186 | Frontmatter keys accept kebab-case, snake_case, and camelCase |
| 2.1.183 | `Tool(param:value)` permission syntax, e.g. `Agent(model:opus)` |
| 2.1.216 | `${user_config.*}` rejected in shell-form plugin hook commands |

`PreSkillShellCommand` carries a compatibility cost: on 2.1.331 and
older, a settings file naming it opens a dialog at start. The
`Large workflow` row and the alias row have their own pages:
`.claude/rules/plan-before-large-dispatch.md` for the guideline and
`docs/knowledge-corpus/anthropic-model-roster.md` for where each alias
resolves, Bedrock and Mantle included.

The 2.1.216 entry is a shell-injection fix, so a plugin relying on that
substitution in a shell-form command stops working rather than
degrading.

## Open questions this does not answer

- Which of this repo's hook files use a single-segment `if:` pattern.
  The changelog states the rule, not the call sites.
- Whether any behavior here is reversible by configuration.
- Whether this repo's plugins should declare `engines["claude-code"]`
  (2.1.323). No `plugin.json` here sets it today.
- Anything after 2.1.346.

## How to refresh

Run `Skill(night-market-model-and-harness-updates)`. It diffs the
installed version against `.claude/upstream-baseline.json` and reads
the changelog as a mandatory source, so the next range lands here with
its own delta rather than a re-reading of this one.
