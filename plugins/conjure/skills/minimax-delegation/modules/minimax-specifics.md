# MiniMax-Specific Configuration

## Model Reference

`MiniMax-M4` is the default model, and `MiniMax-M3.1-Flash` is the fast
tier. MiniMax retired the M2.5 and M2.7 families on 2026-11-18 and lists
`MiniMax-M3` as legacy. Plan users calling a retired name are routed to
M3.1-Flash, while pay-as-you-go requests to one fail ([models][models]).

| Model | Use Case | Context | Thinking |
|-------|----------|---------|----------|
| `MiniMax-M4` | Complex analysis, large context | 1,000,000 tokens | On, depth set by `effort` |
| `MiniMax-M3.1-Flash` | Fast, simple tasks | 1,000,000 tokens | On, depth set by `effort` |
| `MiniMax-M3` | Legacy, still served | 1,000,000 tokens | On, depth not tunable |

All three are multimodal. `effort` takes `low` through `max` on M4 and
M3.1-Flash and defaults to `max` when omitted, the setting that spends
the most output tokens ([text generation][textgen]).

## Cost Reference (USD per 1M tokens)

Standard-tier list prices, read from the [pricing page][pricing] on
2026-12-13. Verify there before budgeting on these numbers.

| Model | Input | Output |
|-------|-------|--------|
| `MiniMax-M4` | $0.80 | $3.10 |
| `MiniMax-M3.1-Flash` | $0.15 | $0.60 |
| `MiniMax-M3`, up to 512K input tokens | $0.30 | $1.20 |
| `MiniMax-M3`, above 512K input tokens | $0.60 | $2.40 |

The M3 rows carry a permanent 50% discount. The current models list one
price at any prompt length.

[models]: https://platform.minimax.io/docs/faq/models.md
[textgen]: https://platform.minimax.io/docs/guides/text-generation.md
[pricing]: https://platform.minimax.io/docs/pricing/overview.md

## CLI Options

Text generation lives behind the `mmx text chat` subcommand.

| Flag | Purpose |
|------|---------|
| `--message "prompt"` | Specify the prompt. Repeat for multi-turn input |
| `--model <name>` | Select model |
| `--system "text"` | Set a system prompt |
| `--output json` | JSON output instead of text |
| `--stream` | Stream the response |
| `--messages-file -` | Read a JSON message array from stdin |

There is no `@path` file-reference syntax and no documented temperature
flag. `delegation_executor.py` reads requested files and inlines their
contents into `--message`.

## Environment Variables

| Variable | Purpose |
|----------|---------|
| `MINIMAX_REGION` | `global` or `cn` |
| `MINIMAX_BASE_URL` | Override the API base URL |
| `MINIMAX_OUTPUT` | `text` or `json` |
| `MINIMAX_TIMEOUT` | Request timeout in seconds |
| `MMX_CONFIG_DIR` | Directory holding `config.json` (default `~/.mmx`) |

`mmx` reads no `MINIMAX_API_KEY`. Pass a key with `mmx auth login
--api-key` or the per-command `--api-key` flag.

Set `MMX_CONFIG_DIR` when `mmx` runs from a subprocess or CI job whose
home directory differs from where the login happened. Without it, a
delegation that works in a terminal reports itself unauthenticated.

## Regional Endpoints

| Region | OpenAI-compatible | Anthropic-compatible | Documentation |
|--------|-------------------|----------------------|---------------|
| Global | `https://api.minimax.io/v1` | `https://api.minimax.io/anthropic` | `https://platform.minimax.io/docs` |
| China | `https://api.minimaxi.com/v1` | `https://api.minimaxi.com/anthropic` | `https://platform.minimaxi.com/docs` |

Keys are issued per region and do not work across regions. API-key login
probes both regions and saves the one that accepts the key, so the base
URL rarely needs setting by hand.

## Context Inclusion Patterns

- Pass file contents inside `--message`. The CLI resolves no file paths.
- `delegation_executor.py` inlines up to 96 KiB of file context, which
  keeps the prompt under the operating system limit on a single argument.
- For larger corpora, split the work across several delegations rather
  than raising the cap.

## MiniMax-Specific Troubleshooting

### Command Not Found

Install the official CLI with `npm install -g mmx-cli`. The binary is
`mmx`. A binary named `minimax` comes from an unrelated third-party
package and is not used here.

### Authentication Failures

Run `mmx auth status`. If it fails inside automation but passes in a
terminal, set `MMX_CONFIG_DIR` to the directory holding the credentials.

### Rate Limit (HTTP 429)

- Consider `MiniMax-M3.1-Flash`, which costs less per call than M4.
- Check remaining quota with `mmx quota`.

### Wrong Region

An authentication error right after a successful login usually means the
account belongs to the other region. Set it explicitly with `mmx config
set --key region --value cn` (or `global`). Re-sending the same key to
the other region's host does not work, because keys are region-bound.
