# Skills-Eval Scripts

The skills-eval tools are Python scripts in the plugin's own `scripts/`
folder. This directory holds no executables. The commands below run from
any folder. Replace `skills/` with the directory that holds your skills.
`uv` supplies PyYAML, which the scripts import.

Each script takes one path and writes its report to stdout, or to
`--output FILE`. The `--format` flag, on the scripts that have it,
accepts `text` (the default) or `json`.

## Tools

### skills_auditor.py

Scores every skill under a directory and lists the ones that need work.

```bash
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/skills_auditor.py" skills/
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/skills_auditor.py" skills/ --format json --output audit.json
```

### compliance_checker.py

Checks skills against the frontmatter and structure rules.
`--rules-file` loads custom rules. The script exits 0 whatever it finds.
To gate on the result, use `abstract-skills check`, which exits 1 on a
non-compliant report:

```bash
uv run --no-project --with-editable "${CLAUDE_PLUGIN_ROOT}" \
  abstract-skills check skills/
```

```bash
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/compliance_checker.py" skills/
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/compliance_checker.py" skills/ --format json
```

### improvement_suggester.py

Builds an improvement plan for one skill. Pass the skill directory or its
`SKILL.md`.

```bash
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/improvement_suggester.py" skills/skills-eval-playbook
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/improvement_suggester.py" skills/skills-eval-playbook/SKILL.md --format json
```

### token_usage_tracker.py

Estimates tokens per skill against a per-skill limit (default 2000).

```bash
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/token_usage_tracker.py" skills/
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/token_usage_tracker.py" skills/ --optimal-limit 1500
```

### tool_performance_analyzer.py

Times each executable file under the directory by running it with
`--help`. Point it only at code you trust: it executes what it finds.

```bash
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/tool_performance_analyzer.py" skills/skills-eval-playbook
```

## Shared helpers

The parsing and token helpers are in the plugin package:

```python
from abstract.frontmatter import FrontmatterProcessor
from abstract.tokens import estimate_text_tokens
```

## CI example

```yaml
- name: Skill compliance
  working-directory: plugins/abstract
  run: uv run abstract-skills check skills/
```
