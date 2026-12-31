---
name: upgrade-project
description: "Update existing project configurations to current best practices with selective component upgrades"
---

# Attune Upgrade-Project Command

Add missing configurations or update existing ones to match current best practices.

## When To Use

Use this command when you need to:
- Update project tooling to current standards
- Add missing configurations to existing project
- Upgrade specific components (Makefile, workflows, hooks)
- Bring legacy project up to modern standards
- Selectively update outdated configurations

## When NOT To Use

Avoid this command if:
- Starting new project from scratch (use `/attune:project-init`)
- All configurations current and complete
- Need full reinitialization (backup and reinitialize)
- Custom configurations that shouldn't be standardized

## Usage

```bash
# Interactive upgrade - shows what's missing
/attune:upgrade-project

# Upgrade specific component
/attune:upgrade-project --component workflows
/attune:upgrade-project --component makefile
/attune:upgrade-project --component pre-commit
```

## What This Command Does

1. **Detects project language** and existing configurations
2. **Lists missing and outdated configurations**
3. **Adds the missing files** of the chosen component
4. **Replaces outdated files** only with `--update`, keeping each old file
   as `<name>.bak`

## Workflow

```bash
# Show what is missing or outdated, write nothing
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/attune_upgrade.py" --path . --status

# Add the missing files of one component
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/attune_upgrade.py" --path . \
  --component workflows
```

`--update` replaces outdated files, `--dry-run` previews, and `--force`
skips the prompts. A replaced file is rendered from the template, so copy
any custom Makefile targets back from the `.bak` file.

## Components

- `makefile`: the Makefile
- `workflows`: GitHub Actions workflows
- `pre-commit`: `.pre-commit-config.yaml`
- `gitignore`: `.gitignore`
- `build`: `pyproject.toml`, `Cargo.toml`, or `package.json` and
  `tsconfig.json`
- `all`: every component (default)

An outdated file is a Makefile without the generated help target, or a
workflow that pins an older major version of an action.

## Examples

### Add Missing Workflows

```bash
/attune:upgrade-project --component workflows
```

### Update an Outdated Makefile

```bash
/attune:upgrade-project --component makefile --update
```

## Validation After Upgrade

```bash
/attune:validate
```

Check that all configurations are up-to-date.

## Related Commands

- `/attune:project-init` - Initialize new project from scratch
- `/attune:validate` - Validate current project setup
