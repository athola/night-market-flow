---
name: workflow-setup
description: Configures GitHub Actions CI/CD workflows for testing, linting, and deployment. Use when setting up automation for a Python, Rust, or TypeScript project.
globs: "**/.github/workflows/*.yml"
alwaysApply: false
# Custom metadata (not used by the agent for matching):
tools: [Read, Write, Bash]
category: infrastructure
tags: [github-actions, ci-cd, workflows, automation, testing]
complexity: intermediate
estimated_tokens: 1500
---

# Workflow Setup Skill

Set up GitHub Actions workflows for continuous integration and deployment.

## When To Use

- Need CI/CD for a new project
- Adding missing workflows to existing project
- Updating workflow versions to latest
- Automating testing and quality checks
- Setting up deployment pipelines

## When NOT To Use

- GitHub Actions workflows already configured and current
- Project uses different CI platform (GitLab CI, CircleCI, etc.)
- Not hosted on GitHub
- Use `/attune:upgrade-project` instead for updating existing workflows

## Standard Workflows

### Python Workflows

1. **test.yml** - Run pytest on push/PR
2. **lint.yml** - Run ruff linting
3. **typecheck.yml** - Run mypy type checking
4. **publish.yml** - Publish to PyPI on release

### Rust Workflows

1. **ci.yml** - Combined test/lint/check workflow
2. **release.yml** - Build and publish releases

### TypeScript Workflows

1. **test.yml** - Run Jest tests
2. **lint.yml** - Run ESLint
3. **build.yml** - Build for production
4. **deploy.yml** - Deploy to hosting (Vercel, Netlify, etc.)

## Workflow

### 1. Check Existing Workflows

```bash
ls -la .github/workflows/
```
### 2. Identify Missing Workflows

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/attune_upgrade.py" \
  --component workflows --dry-run
```

The language is detected from the project. Pass `--lang` when the script
cannot tell. The preview lists each workflow file it would add.

**Verification:** The preview ends with `Would add N missing files`.

### 3. Render Workflow Templates

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/attune_upgrade.py" \
  --component workflows --force
```

`--force` skips the confirmation prompt, which a session cannot answer.
Only missing files are written. An existing workflow is replaced when
`--update` is also passed, and the old one is kept as a backup.

**Verification:** Run `git status --short .github/workflows` and check
that it lists the new files.

### 4. Validate Workflows

```bash
# Syntax, expressions, and shellcheck over each `run:` step
uv tool run --from actionlint-py --with shellcheck-py actionlint

# Script injection, broad tokens, unpinned actions
uv tool run zizmor --offline .github/workflows
```

Both exit nonzero on a finding. zizmor asks for a commit pin on every
action by default. `.github/zizmor.yml` can allow version tags for the
owners you trust.

## Workflow Best Practices

### Action Versions

The rendered templates carry the current versions, so copy from them. Pin
an action from outside GitHub to a commit and name the version in a
comment, because its owner can move a tag to different code. The templates
pin setup-uv that way. They leave the Codecov, Rust and cargo-deny actions
on tags, which zizmor reports, so pin those after rendering.

### Limits on Every Workflow

- `permissions: contents: read` at the top, widened per job
- `timeout-minutes` on each job, or a hung one runs for 6 hours
- `concurrency` with `cancel-in-progress` for pull requests
- An exact version on every tool a step installs

### Matrix Testing (Python)

```yaml
strategy:
  matrix:
    python-version: ["3.10", "3.11", "3.12"]
    os: [ubuntu-latest, macos-latest, windows-latest]
```

### Caching Dependencies

```yaml
- uses: actions/setup-python@v7
  with:
    python-version: '3.10'
    cache: 'pip'  # Cache pip dependencies
```

### Shell Script Safety in Workflows

When writing inline shell scripts in workflows, ensure proper exit code handling:

```yaml
# BAD - pipeline masks exit code
- run: |
    make typecheck 2>&1 | grep -v "^make\["
    echo "Typecheck passed"  # Runs even if make failed!

# GOOD - use pipefail
- run: |
    set -eo pipefail
    make typecheck 2>&1 | grep -v "^make\["

# GOOD - capture exit code explicitly
- run: |
    output=$(make typecheck 2>&1) || exit_code=$?
    echo "$output" | grep -v "^make\[" || true
    exit ${exit_code:-0}
```

For complex wrapper scripts, run `/pensive:shell-review` before integrating.

## Updating Workflows

To update workflows to latest versions:

```bash
/attune:upgrade-project --component workflows
```

To find what an existing pipeline is missing, such as a limit, a cache or a
checking tool for the project's language, run
`/sanctum:update-ci --scope improvements`.

## Related Skills

- `Skill(attune:project-init-playbook)` - Full project initialization
- `Skill(sanctum:pr-prep)` - PR preparation with CI checks

## Exit Criteria

- [ ] All required workflow files for the detected language exist under `.github/workflows/`
  (Python: test.yml + lint.yml + typecheck.yml; Rust: ci.yml; TypeScript: test.yml + lint.yml +
  build.yml) and contain valid YAML syntax verified by
  `python3 -c "import yaml; yaml.safe_load(open('...'))"`.
- [ ] `actionlint` exits 0 on the created files. After a push, `gh workflow list` names each one.
- [ ] Any inline shell script in a workflow uses `set -eo pipefail` or explicit exit-code
  capture. Pipeline-masked failures (`cmd | grep`) without pipefail are flagged as errors.
- [ ] If the project uses a CI platform other than GitHub Actions (GitLab CI, CircleCI), the
  skill reports this incompatibility and stops rather than generating GitHub-specific files.
