---
name: release-countdown
description: Announce a release, then hold it for a pausable window.
usage: /herald:release-countdown --minutes <1-60> --release <name> --repo <owner/name>
disable-model-invocation: true
---

# Release Countdown

Announce a release and wait. Anyone who can label issues can stop it
during the wait. No option skips the wait.

## Run it

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/release_countdown.py" \
  --minutes 15 --release v1.2.3 --repo owner/name
```

1. Confirm the release name, the repository, and the length of the wait.
2. Check that `RELEASE_WEBHOOK_URL` is set. Do not print its value.
3. Run the command in the background. The wait can be longer than a
   foreground command is allowed to run.
4. Report the exit status. Do not start the release yourself.

## Options

| Option | Effect |
|--------|--------|
| `--minutes` | Length of the wait, 1 to 60 |
| `--release` | Name of the release in the announcement |
| `--repo` | Repository whose issues can pause it |
| `--pause-label` | Issue label that pauses (default `release:pause`) |
| `--webhook-format` | `slack` (default), `discord`, or `generic` |

## Exit status

- `0`: the wait ended and nobody paused it
- `2`: the countdown failed closed. The announcement did not go out, or
  the pause check could not run. Treat the release as stopped
- `3`: an open issue carries the pause label
