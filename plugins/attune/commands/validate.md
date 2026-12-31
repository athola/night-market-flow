---
name: validate
description: "Validate project structure and configurations against best practices with detailed issue reporting"
---

# Attune Validate Command

Check project setup against best practices, identify issues, and recommend improvements.

## When To Use

Use this command when you need to:
- Validate project structure and configurations
- Check for missing required files or settings
- Identify configuration issues before deployment
- Audit project against best practices
- Verify setup after initialization or upgrades

## When NOT To Use

Avoid this command if:
- Just initialized project (likely passing all checks)
- Need to fix issues: validate only reports them (use upgrade-project)
- Looking for code quality issues (use linting/testing instead)
- Validating specific component only (check component directly)

## Usage

```bash
# Validate current project
/attune:validate

# Validate specific path
/attune:validate --path /path/to/project

# Show detailed report
/attune:validate --verbose
```

## What This Command Does

1. **Detects project language** and type
2. **Checks for required files** and configurations
3. **Validates file contents** (e.g., proper Makefile targets)
4. **Reports issues and recommendations**

## Validation Checks

The validator checks that files exist. It does not judge their contents,
beyond counting Makefile targets, pre-commit hooks and `.gitignore` lines.

| Category | Checks |
|----------|--------|
| Git | repository initialized, `.gitignore` present |
| Build | `pyproject.toml`, `Cargo.toml`, or `package.json` and `tsconfig.json`, and a `Makefile` |
| Code quality | `.pre-commit-config.yaml`, and `[tool.mypy]` for Python |
| CI/CD | the language's workflow files under `.github/workflows/` |
| Structure | `src/`, a test directory (Rust may test inline), `README.md` |

## Output Format

```
Project Validation Report
============================================================
Project: my-awesome-project
Language: python
Path: /home/user/my-awesome-project
```

The report then lists each check under its category, followed by a score.

## Exit Codes

- `0` - All checks passed
- `1` - No verdict (the validator crashed, or could not detect the language)
- `2` - Major issues (missing required files), or any failed check with
  `--strict`
- `3` - Minor issues (warnings only)

## Examples

### Example 1: Quick Validation

```bash
/attune:validate
```

### Example 2: CI Integration

A CI runner has no plugins installed, so the job runs the script from a
night-market checkout.

```yaml
# .github/workflows/validate.yml
name: Project Structure Validation

on: [push, pull_request]

jobs:
  validate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: actions/checkout@v7
        with:
          repository: athola/night-market-flow
          path: .night-market
      - name: Validate project structure
        run: |
          python3 .night-market/plugins/attune/scripts/validate_project.py --strict
```

## Related Commands

- `/attune:project-init` - Initialize new project
- `/attune:upgrade-project` - Fix validation issues automatically
