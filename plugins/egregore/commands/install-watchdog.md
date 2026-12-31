---
name: install-watchdog
description: >-
  Install the egregore watchdog daemon for automatic
  session relaunching
usage: /egregore:install-watchdog [interval] [workdir]
---

# install-watchdog

Install a system-level daemon that monitors the egregore
and relaunches it after crashes, rate limits, or context
overflows.

Invoke `Skill(egregore:install-watchdog-playbook)`, which carries the launchd
and systemd installation steps and the troubleshooting.

## Prerequisites

- `jq` must be installed (used to parse manifest and
  budget files).
- The agent CLI must be on your PATH: `claude` by default,
  or the first word of `agent.relaunch_command` in
  `.egregore/config.json`.

## Arguments

Both are positional, and are passed to the installer as written.

| Argument   | Default           | Description                       |
|------------|-------------------|-----------------------------------|
| `interval` | 5 minutes         | Seconds on macOS, minutes on Linux |
| `workdir`  | current directory | Project the watchdog runs in      |

The session's time window belongs to the manifest
(`/egregore:summon --window`), and the watchdog reads it there.

## See Also

- `/egregore:uninstall-watchdog` to remove the daemon.
- `/egregore:summon` to start processing.
