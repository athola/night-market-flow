---
name: dismiss
description: >-
  The ONLY way to stop the egregore. Human-initiated
  graceful shutdown that saves all state.
usage: /egregore:dismiss
---

# dismiss

The sole mechanism for stopping the egregore.
The egregore runs indefinitely by default and will
never stop on its own. Only a human issuing this
command can end an egregore session.

All in-progress work is saved so it can be resumed
later with `/egregore:summon`.

## What It Does

Run this command first:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/manifest.py" dismiss
```

It records the dismissal in `.egregore/manifest.json`, pauses
every unfinished item at its pipeline position, and removes the
pidfile (`.egregore/pid`). From then on the hooks let the session
stop, `manifest.py next` returns `null`, and the watchdog does
not relaunch.

Then cancel any scheduled cron jobs (progress pulses, work-scan
polls) that the orchestrator created.

## Important

The egregore never dismisses itself. It is designed to
run autonomously and indefinitely, scanning for new work
after completing its current manifest. This command is
the only way to interrupt that cycle.

If you want the egregore to stop after processing a
fixed set of items without manual intervention, use
`/egregore:summon --bounded` instead of dismissing.

## When To Use

- You need to reclaim your machine or API quota.
- You want to review progress before the egregore
  continues.
- Something went wrong and you want to stop processing
  before more items are affected.
- You are done with the egregore for now and want a
  clean shutdown.

## See Also

- `/egregore:summon` to start or resume processing.
- `/egregore:status` to review current state before
  dismissing.
