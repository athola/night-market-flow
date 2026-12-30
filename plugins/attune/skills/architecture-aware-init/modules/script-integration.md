---
module: script-integration
category: tooling
dependencies: []
estimated_tokens: 500
---

# Script Integration

The skill is interactive by default but ships with three Python
scripts under `plugins/attune/scripts/` for automation and reuse.

## Architecture Research Script

```bash
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/architecture_researcher.py" \
  --project-type web-api \
  --complexity complex \
  --team-size 5-15
```

Returns a recommendation with:

- Primary paradigm and rationale
- Trade-offs and mitigations
- Alternative paradigms considered
- Confidence level

## Template Customizer Script

```bash
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/template_customizer.py" \
  --paradigm hexagonal \
  --module my_project \
  --language python
```

Prints the paradigm-appropriate directory structure (e.g.,
`domain/ports/` and `infrastructure/` for hexagonal). It writes nothing.
Templates exist for `functional-core`, `hexagonal` and `layered`; any other
paradigm raises `Unknown paradigm`.

## Full Interactive Flow

```bash
# Interactive
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/attune_arch_init.py" \
  --name my-project

# Non-interactive with explicit architecture
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/attune_arch_init.py" \
  --name my-project \
  --project-type web-api \
  --domain-complexity moderate \
  --team-size 5-15 \
  --language python \
  --arch hexagonal \
  --accept-recommendation
```
