---
name: notify
description: Send one alert to GitHub or a webhook.
usage: /herald:notify <event> [--detail <text>] [--source <name>] [--no-issue] [--dry-run]
disable-model-invocation: true
---

# Notify

Send one alert as a GitHub issue in the current repository, as a webhook
message, or both.

## Run it

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/notify.py" pipeline_failure \
  --source ci --detail "Build failed on main" --dry-run
```

Events: `crash`, `rate_limit`, `pipeline_failure`, `completion`,
`watchdog_relaunch`.

1. Run the command with `--dry-run` and show the output to the person.
2. Ask before sending. The issue is visible to everyone who can read the
   repository.
3. Run it again without `--dry-run`.

## Options

| Option | Effect |
|--------|--------|
| `--detail` | What happened |
| `--source` | Who reports it. It starts the title and is the first label |
| `--item-id`, `--item-ref` | The work item, and a link to it |
| `--stage`, `--step` | Where in a pipeline it happened |
| `--no-issue` | Send to the webhook only |
| `--webhook-format` | `generic` (default), `slack`, or `discord` |
| `--dry-run` | Show the alert and send nothing |

The webhook URL is read from `HERALD_WEBHOOK_URL`. Do not put it on the
command line: the URL is a credential.

## Exit status

- `0`: every requested channel took the alert
- `1`: at least one channel failed. The output names it
- `2`: the request was wrong, such as an unknown event

Report the outcome of each channel. The GitHub issue needs an
authenticated `gh` CLI. The webhook needs `curl`.
