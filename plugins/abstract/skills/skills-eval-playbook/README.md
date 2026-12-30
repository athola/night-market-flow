# Skills Evaluation

detailed skill analysis and quality improvement tools.

## Usage

The scripts run from any folder. Replace `skills/` with the directory that
holds your skills. `uv` supplies PyYAML, which the scripts need.

```bash
# Score every skill under a directory
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/skills_auditor.py" skills/

# Improvement plan for one skill (its directory or SKILL.md)
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/improvement_suggester.py" skills/skills-eval-playbook

# Compliance gate: exits 1 on a non-compliant report
uv run --no-project --with-editable "${CLAUDE_PLUGIN_ROOT}" \
  abstract-skills check skills/
```

## Tools

- **skills_auditor.py**: scores and inventories skills
- **improvement_suggester.py**: improvement plan for one skill
- **compliance_checker.py**: standards report (always exits 0)
- **token_usage_tracker.py**: tokens per skill against a limit
- **tool_performance_analyzer.py**: times executables with `--help`

Flags for each are in `scripts/README.md`.

## Key Metrics

- Structure compliance
- Token efficiency
- Documentation quality
- Tool integration
- Activation reliability

## Quick Validation

In a checkout of this repository, `make check` in `plugins/abstract` runs
the plugin's own validation.
