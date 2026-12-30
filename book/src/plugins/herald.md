# herald

Shared notification library for agent workflows and CI.

## Overview

Herald was extracted from egregore to provide independent
notification capabilities. Any plugin can send alerts
through herald without depending on the full egregore
orchestrator.

Other plugins load herald's Python API directly (guarded
with try/except per ADR-0001). A person runs the same
scripts through two commands. Herald also registers one
`Stop` hook, `double_shot_latte.py`, and declares no skills
or agents.

## Installation

```bash
/plugin install herald@night-market-flow
```

## Features

- GitHub issue creation via `gh` CLI
- Webhook delivery to Slack, Discord, or generic endpoints
- SSRF protection with URL validation
- Configurable source labels for multi-plugin use

## Commands

| Command | Description |
|---------|-------------|
| `/herald:notify` | Send one alert as a GitHub issue, a webhook message, or both |
| `/herald:release-countdown` | Announce a release and hold it while anyone can pause it |

## Alert Events

| Event | Value | Description |
|-------|-------|-------------|
| `CRASH` | `crash` | Process or agent crash |
| `RATE_LIMIT` | `rate_limit` | API quota exceeded |
| `PIPELINE_FAILURE` | `pipeline_failure` | Build or deploy failure |
| `COMPLETION` | `completion` | Task finished |
| `WATCHDOG_RELAUNCH` | `watchdog_relaunch` | Watchdog restarted agent |

## Usage

```python
from notify import AlertContext, AlertEvent, alert

alert(
    event=AlertEvent.CRASH,
    ctx=AlertContext(detail="Worker process crashed", source="my-plugin"),
)
```

See the [herald README](../../../plugins/herald/README.md)
for webhook examples.
