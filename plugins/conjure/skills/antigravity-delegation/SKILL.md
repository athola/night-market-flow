---
name: antigravity-delegation
description: Delegates to Google's Antigravity CLI (agy). Use when delegation-core selects Antigravity.
alwaysApply: false
category: delegation-implementation
tags:
- antigravity
- agy
- google
- cli
- delegation
dependencies:
- delegation-core
tools:
- agy
- delegation_executor.py
usage_patterns:
- antigravity-cli-integration
- second-opinion-review
complexity: intermediate
estimated_tokens: 1000
references:
- delegation-core/shared-shell-execution.md
- delegation-core/modules/handoff-patterns.md
---

# Antigravity CLI Delegation

## Overview

`agy -p` with no flags edits files and runs commands without asking.
Delegate through the executor, which makes every run read-only unless
you name `--write`.

Google's Antigravity CLI replaced Gemini CLI for individual accounts on
2026-06-18. Everything below was measured on agy 1.6.4 on 2026-12-27,
except where a line says otherwise.

## When To Use

- `delegation-core` selected `antigravity` for the task
- You want findings from a second model on code you will check yourself
- The machine has a Google sign-in and no `GEMINI_API_KEY`

## When NOT To Use

- The prompt or its files must not reach Google
- The task needs shell commands. A delegated run refuses them. Run the
  tests yourself afterward

## Prerequisites

```bash
curl -fsSL https://antigravity.google/cli/install.sh | bash
agy login
```

The registry needs agy 1.5.28 or later, because older versions have no
`login --status` to ask. `agy update` moves an old one forward.

## Quick Start

Run these from `plugins/conjure`:

```bash
# Read-only, which is also what a bare call gets
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/delegation_executor.py" antigravity \
  "List defects in this file, each with its line and a failing input" \
  --files src/parser.py

# Edits allowed in the current workspace
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/delegation_executor.py" antigravity \
  "Fix the off-by-one in src/parser.py. Change no other file." --write

# Continue a session by the id printed on stderr
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/delegation_executor.py" antigravity \
  "Now cover the empty input" --write --resume <session-id>
```

`make -C plugins/conjure delegate-antigravity PROMPT='...'` runs the
read-only form.

## What Each Mode Holds

| Mode | Flags sent | What it stops |
|------|-----------|---------------|
| read (default) | `--settings` with deny rules, `allowNonWorkspaceAccess` off | Edits, commands, MCP tools, URL fetches, and reads of your home directory |
| write | `--mode accept-edits --sandbox`, no access outside the workspace | Commands with no allow rule of yours, and writes to your home directory |

- **`--mode plan` is not read-only.** It asks the model to plan. The
  deny rules are enforced, and they held in a subagent.
- **Your own allow rules still count in write mode.** A command that
  `~/.gemini` settings already allow will run.
- **`/tmp` is open in both modes.** A read-only run can read files there,
  and a write run can also write them.
- **Do not add `--dangerously-skip-permissions`.** agy prints it as the
  remedy when it refuses a command. Report the refusal instead.

## Reading The Result

The executor prints the answer on stdout and notes on stderr.

| Note | Meaning |
|------|---------|
| `Tools refused: Bash` | agy exited 0 and said `SUCCESS` without doing that part |
| `Files changed while it ran: ...` | What git saw. Read that diff |
| `No tracked or untracked file changed` | A write run edited nothing, whatever it says |
| `Session: <id>` | Pass to `--resume` |

agy leaves deny-rule refusals out of its report. A read-only run that
was told to write says so only in its answer.

## Smart Delegation

`antigravity` declares the `code_execution` strength and ranks behind
gemini, qwen and minimax in the candidate order. It declares no model
ids, because `agy models` lists what the signed-in account may use.
`smart_delegate` always runs it read-only.

## Antigravity-Specific Details

| Property | Value |
|----------|-------|
| Binary | `agy` |
| Headless form | `agy -p <prompt>`, sent last |
| File context | Inlined. Print mode does not expand `@path` |
| Slash commands | Turned off, or a prompt that starts with `/` runs as one |
| Timeout | `--print-timeout`, 10 seconds under the executor's own |
| Auth probe | `agy login --status`. Exit 1 when signed out is from the docs |
| Quota | `agy usage` |
| Updates | Turned off for delegated runs. agy replaces its own binary |

Each run saves a conversation in the signed-in account. When `agy` is the
only provider signed in, attune and egregore delegate to it by default.
Set `CONJURE_DELEGATION=off` to keep that work local.

## Exit Criteria

- [ ] `delegation_executor.py antigravity --verify` printed `OK`
- [ ] The run was read-only, or the operator authorized the edits
- [ ] Every `Tools refused` and `Files changed` note was read and
      reported
- [ ] After a write run, the caller read the diff and ran the tests
- [ ] Each finding reported from a review was checked in the source
