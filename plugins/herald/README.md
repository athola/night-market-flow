# Herald

Standalone notification system for agent workflows and CI.
Provides GitHub issue alerts and webhook support
(Slack, Discord, generic).

## Overview

Herald was extracted from the egregore plugin to allow
independent installation of notification functionality.
Any plugin can use herald to send alerts without depending
on the full egregore orchestrator.

## Features

- GitHub issue creation via `gh` CLI
- Webhook delivery to Slack, Discord, or generic endpoints
- SSRF protection with URL validation
- Configurable source labels for multi-plugin use

## Usage

The module is `scripts/notify.py`, which is not an installed package: put
herald's `scripts/` directory on `sys.path` before importing it.

```python
from notify import AlertContext, AlertEvent, alert

# Send a GitHub issue alert
alert(
    event=AlertEvent.CRASH,
    ctx=AlertContext(detail="Worker process crashed", source="my-plugin"),
)

# Send to Slack webhook
alert(
    event=AlertEvent.PIPELINE_FAILURE,
    webhook_url="https://hooks.slack.com/services/T00/B00/xxx",
    webhook_format="slack",
    ctx=AlertContext(detail="Build failed on main"),
)
```

`alert()` returns True when at least one channel took the alert.

## Commands

| Command | Description |
|---------|-------------|
| `/herald:notify` | Send one alert as a GitHub issue, a webhook message, or both |
| `/herald:release-countdown` | Announce a release and hold it while anyone can pause it |

`/herald:notify` reads its webhook URL from `HERALD_WEBHOOK_URL` and
shows the alert without sending it under `--dry-run`. Both commands run
only when a person types them.

## Alert Events

| Event | Value | Description |
|-------|-------|-------------|
| CRASH | `crash` | Process or agent crash |
| RATE_LIMIT | `rate_limit` | API quota exceeded |
| PIPELINE_FAILURE | `pipeline_failure` | Build/deploy failure |
| COMPLETION | `completion` | Task finished |
| WATCHDOG_RELAUNCH | `watchdog_relaunch` | Watchdog restarted agent |

## Release Countdown

`scripts/release_countdown.py` holds a release for a window anyone can
pause and nobody can skip (ADR-0029). It announces the release to the
webhook in `RELEASE_WEBHOOK_URL`, waits `--minutes` (1 to 60), and stops
the release when an open issue carries the pause label (default
`release:pause`). Anyone who can label issues can pause.

```bash
RELEASE_WEBHOOK_URL=https://hooks.slack.com/services/... \
  python3 scripts/release_countdown.py --minutes 15 --release v1.2.3 --repo owner/name
```

It exits 0 when the release may leave, 3 when it was paused, and 2 when
it failed closed: an announcement that did not go out, or a pause check
that could not run, stops the release. This repository's publish
workflow runs it only when the `RELEASE_COUNTDOWN_MINUTES` repository
variable is set.

## Stop-Hook Continuation Judge

The alerts and the release countdown above work with any tool. The
judge below is a Claude Code extra: it runs on Claude Code's `Stop`
event and reads its transcript format.

Herald registers a `Stop` hook, `double-shot-latte`, that decides
whether the agent has more autonomous work to do when a turn ends.
It reads the last assistant message and continues only on an
explicit statement of intent to keep working.
A question, a handoff, or a completion signal lets the turn stop.
The default is to stop, so finished work is not nagged.

To prevent runaway loops, the judge allows up to 10 consecutive
auto-continue cycles (configurable) before pausing to check in. A
turn you start resets the count; time between turns does not.
When the limit is reached it stops, names the limit, and invites
you to reply if more work remains.
The counter is then reset, so a resumed run starts a fresh budget
rather than re-tripping the limit.

### Configuration

| Variable | Default | Effect |
|----------|---------|--------|
| `DOUBLE_SHOT_LATTE_MAX_CONTINUATIONS` | `10` | Consecutive auto-continue cycles allowed before a check-in. A non-positive-integer value falls back to the default. |
| `DOUBLE_SHOT_LATTE_LLM` | unset | Set to `1` to consult an LLM as a tiebreaker on ambiguous turns. |
| `DOUBLE_SHOT_LATTE_MODEL` | `haiku` | Model used for the optional LLM tiebreaker when it runs through the `claude` CLI. |
| `DOUBLE_SHOT_LATTE_JUDGE_CMD` | unset | Another command for the tiebreaker, such as `llm -m gpt-4o-mini` or `ollama run llama3.2`. It reads the prompt on stdin and prints `{"should_continue": true, "reasoning": "..."}`, alone or as the last line or closing fenced block of its reply. A command that is set but cannot be used is reported on stderr and never replaced by `claude`. |

The judge is pure Python standard library and needs no `jq`,
`claude` CLI, or `/tmp`, so it behaves the same on Linux, macOS,
and Windows.
The optional LLM tiebreaker falls back to the deterministic
verdict when its command is unavailable or its reply cannot be
read, so the default behavior never depends on the network.

## Design note

Herald registers no skills intentionally. It is a hook-and-script
library: other plugins call its scripts directly or invoke its hooks
rather than using it as a skill source. Its two commands add nothing to
that library. They are how a person runs the scripts. Adding skills here
would create an inappropriate coupling layer between notification
mechanics and skill dispatch.

## Development

```bash
make deps    # Install dependencies
make test    # Run tests
make check   # Run all checks (lint, type-check, test)
```
