---
id: anthropic-model-roster
title: Anthropic Model Roster, Pricing, and Context Windows
maturity: growing
importance_score: 77
routing_type: both
tags:
  - anthropic
  - models
  - pricing
  - tiering
  - context-window
  - budget
sources:
  - https://platform.claude.com/docs/en/about-claude/models/overview
  - https://platform.claude.com/docs/en/about-claude/pricing
  - https://platform.claude.com/docs/en/about-claude/model-deprecations
  - https://platform.claude.com/docs/en/build-with-claude/effort
  - https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool
related_artifacts:
  - .claude/upstream-baseline.json
  - docs/agent-model-matrix.md
  - plugins/phantom/src/phantom/cost.py
  - plugins/phantom/src/phantom/loop.py
  - .claude/skills/night-market-model-and-harness-updates/SKILL.md
last_updated: 2026-12-13
---

## Synopsis

Capability does not track price linearly across the roster, and tier
names do not tell you where a model sits. This entry is the lookup
table that settles both questions: which model to reach for, and what
it costs when you do.

Verified against the model cards on 2026-12-13. Refresh through
`Skill(night-market-model-and-harness-updates)`, which reads the cards
as a mandatory source.

## Current roster

| Tier | API ID | In / Out per MTok | Context | Max out | Latency | API default effort |
|------|--------|-------------------|---------|---------|---------|--------------------|
| Frontier | `claude-fable-5-2` | $8 / $40 | 1M | 128k | Moderate | `high` |
| Deep | `claude-opus-5-5` | $4 / $20 | 1M | 128k | Moderate | `medium` |
| Standard | `claude-sonnet-5-5` | $2 / $10 | 1M | 128k | Fast | `high` |
| Lightweight | `claude-haiku-5-5` | $0.10 / $0.50 to $0.50 / $2.50 | 1M | 128k | Fastest | `medium` |

Released 2026-11-09 (Fable 5.2), 2026-09-22 (Opus 5.5), 2026-09-28
(Sonnet 5.5) and 2026-10-07 (Haiku 5.5). All four have a June 2026
knowledge cutoff, and none retires before September 2027.

Claude Code's aliases resolve to these on the Anthropic API: `fable`
and `best` to Fable 5.2, `opus` to Opus 5.5, `sonnet` to Sonnet 5.5 and
`haiku` to Haiku 5.5. Third-party platforms resolve some aliases to
older models, and Bedrock's `sonnet` still means Sonnet 4.5.

## What the cards settle that the names do not

**Haiku 5.5 is priced by prompt length.** It costs $0.10 / $0.50 up to
100k prompt tokens and $0.50 / $2.50 above, five times more. Any flat
cost table has to pick one tier. This repo's tables pick the higher one,
so a budget guard fails toward stopping early.

**Every current model has 1M context and 128k output.** Haiku used to
be the exception at 200k. A task sized for Opus now fits Haiku, though
Haiku 5.5's tokenizer counts the same text as about 30% more tokens
than Haiku 4.5 did.

**Default effort is no longer `high` everywhere.** Opus 5.5 and Haiku
5.5 default to `medium` on the API. Fable 5.2 and Sonnet 5.5 default to
`high`. A request that omits `effort` on Opus 5.5 runs one level lower
than the same request did on Opus 5. The five levels are unchanged:
`low`, `medium`, `high`, `xhigh` and `max`, and all four current models
accept all five.

**Fable is the top tier, not a creative tier.** Fable 5.2 is built for
demanding reasoning and long-horizon agentic work at twice the price of
Opus 5.5. The models overview says to start with Opus 5.5 and move to
Fable 5.2 when evals on Opus 5.5 at higher effort still fall short.
Fable and Opus now share the same latency class.

**Thinking is adaptive and sometimes cannot be turned off.** Fable 5.2
and Opus 5.5 think on every request. Sonnet 5.5 and Haiku 5.5 think by
default and can be told not to: Sonnet 5.5 takes
`thinking: {"type": "between_tools"}` and Haiku 5.5 takes
`{"type": "disabled"}`, each at `high` effort or below. Manual
`budget_tokens` thinking is not accepted after the 4.6 generation. The
cards say to omit `temperature`, `top_p` and `top_k`, and Sonnet 5.5
rejects any of them with a 400.

**Computer use changed shape.** The four current models accept computer
use on the Claude API only through `computer_toolset_20260801`, which
needs no beta header. They return 400 for `computer_20251124`. Sonnet 5
and Opus 5 are the newest models that still accept the older tool.

**Mythos has limited availability.** Claude Mythos 5.2 shares Fable
5.2's specs and pricing but is offered only to organizations verified
through Anthropic's verification programs, such as the Cyber
Verification Program. Claude Code exposes no alias for it.

## Previous generation, still active

| Model | In / Out per MTok | Retires no sooner than |
|-------|-------------------|------------------------|
| Fable 5.1 | $10 / $50 | 2027-09-01 |
| Fable 5 | $10 / $50 | 2027-06-09 |
| Opus 5 | $5 / $25 | 2027-07-24 |
| Sonnet 5 | $2 / $10 | 2027-06-30 |
| Haiku 4.5 | $1 / $5 | 2026-10-15, still listed active |

Sonnet 5 launched at an introductory $2 / $10 that was due to rise to
$3 / $15 on 2026-09-01. The rise was cancelled, and $2 / $10 is now its
standard price.

## Deprecation watch

| Model | Status |
|-------|--------|
| Opus 4.5 | Deprecated 2026-11-23, retires 2027-01-22. Replacement: Opus 5.5 |
| Sonnet 4.5 | Retired on the Claude API 2026-11-30. Still on Bedrock `bedrock-runtime` |
| Opus 4.1 | Retired 2026-08-05, calls return 404 |
| Opus 4.8, 4.7 and 4.6, Sonnet 4.6 | Active, legacy |

Fast mode on Opus 4.8 was deprecated in Claude Code 2.1.316 with removal
set for 2026-11-30. After removal a fast-mode request there errors
rather than falling back, and Opus 5.5 carries the speedup instead.

Legacy Opus generations are $5 / $25, not the $15 / $75 that Opus 4.1
charged. Copying Opus 4.1's rate onto a newer Opus overstates cost
threefold, which is the error this repo's cost tracker once carried.
The rate stays in the tracker's table because pricing a past run needs
it. What retired is the ability to call the model, not the record of
what it cost.

## Why a budget guard needs this table

`CostTracker.budget_exceeded` compares cumulative spend to a limit, so
an unpriced model is billed at whatever the fallback says. The fallback
is $10 / $50, the highest rate any active model charges (Fable 5
and 5.1), so the guard fails toward stopping early.

## Open questions this does not answer

- Whether Claude Code's effort default for a model equals its API
  default. Claude Code 2.1.280 says new models "start at their default"
  without naming the level.
- What each effort level costs in practice. The cards name the
  default, not the token multiplier per level.
- How quickly the roster turns over. This snapshot ages whenever a
  model ships, and nothing here signals that on its own.

## Displaces

- "Haiku is the only current model under 1M context." Haiku 5.5 has
  1M.
- "Effort defaults to `high` on Opus 5 and Sonnet 5." Opus 5.5 defaults
  to `medium`.
- The $3 / $15 list price carried for Sonnet 5.
- Fable's "Slower" latency class. Fable 5.2 is "Moderate", like Opus.
