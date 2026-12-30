---
description: Update pre-commit hooks and CI workflows for recent changes and improvements
usage: /update-ci [--since <ref>] [--scope hooks|workflows|makefiles|improvements|all] [--dry-run]
---

# Update CI/CD Configuration

Bring the CI pipeline up to date in two ways: match it to what changed in
the project, and improve the pipeline itself. The git log shows what changed
since the last run. Unless `--scope` narrows it, every run also asks what
the pipeline is missing: limits, caches, and checking tools for the
project's languages that it does not use yet.

## Arguments

- `--since <ref>` - Git ref or time range to inspect (default: last tag, or `30 days ago` if no tags)
- `--scope hooks|workflows|makefiles|improvements|all` - Limit to pre-commit hooks, GitHub workflows, Makefile CI targets, pipeline improvements, or all (default: `all`)
- `--dry-run` - Show proposed changes without applying them

## What This Command Does

### Phase 1: Determine Change Window

Identify what changed since the last CI update:

```bash
# Find the last CI-related commit as baseline
git log --oneline --all --grep="ci\|pre-commit\|workflow\|hook" -1 --format="%H %ar"

# If --since not provided, use last tag or 30 days
git describe --tags --abbrev=0 2>/dev/null || echo "no tags, using 30 days"

# Gather recent changes within the window
git log --oneline --since="${since}" --stat
```

### Phase 2: Analyze Impact on CI

Review changes and identify what needs CI/CD updates:

| Change Type | CI Impact |
|------------|-----------|
| New/renamed Python scripts | Pre-commit hook paths, lint targets |
| New plugins or skills | Workflow test matrix, validation targets |
| Dependency changes (pyproject.toml) | Workflow install steps, cached deps |
| New test files | Workflow test commands, coverage config |
| Makefile changes | Workflow make targets |
| New workflow-triggering paths | Workflow `paths:` filters |
| Renamed files (kebab → snake) | Pre-commit hook configs, script refs |

Read each CI-related file and cross-reference with the change log:

```bash
# Files to inspect
ls .github/workflows/*.yml .github/workflows/*.yaml 2>/dev/null
ls .pre-commit-config.yaml 2>/dev/null
ls .claude/hooks/ 2>/dev/null
cat Makefile | head -50  # Check make targets referenced by CI
```

### Phase 3: Update Pre-Commit Hooks (if --scope includes hooks)

For each hook configuration found:

1. **Verify hook targets exist**: Check that all referenced scripts/files still exist at their configured paths
2. **Add hooks for new patterns**: If new lintable file types or directories were added, suggest hook additions
3. **Update file patterns**: If files were renamed (e.g., kebab-case to snake_case), update hook path globs
4. **Validate hook tool versions**: Check if pinned tool versions have newer releases

### Phase 3.5: Reconcile Makefile CI Targets (if --scope includes makefiles)

Verify that Makefile targets referenced by workflows and hooks actually exist, and that new targets are wired up:

1. **Extract workflow references**: Parse `.github/workflows/*.yml` for `make <target>` and `$(MAKE) <target>` invocations
2. **Extract hook references**: Parse pre-commit configs and Claude hooks for `make` calls
3. **Diff against actual targets**: Run `make -qp | grep '^[a-zA-Z]' | cut -d: -f1` to list real targets
4. **Flag orphaned references**: Workflow/hook calls a target that no longer exists (renamed or removed)
5. **Flag unwired targets**: New Makefile targets (added in change window) that look CI-relevant (`test-*`, `lint-*`, `check-*`, `validate-*`) but aren't referenced by any workflow
6. **Check per-plugin Makefiles**: If plugins have their own Makefiles, verify those targets are included in the root workflow matrix or composite targets

```bash
# List all make targets in root Makefile
make -qp 2>/dev/null | awk -F: '/^[a-zA-Z]/ && !/Makefile/ {print $1}' | sort

# Find make invocations in workflows
grep -rn 'make ' .github/workflows/ 2>/dev/null

# Find new Makefile targets in change window
git diff "${since}"..HEAD -- '**/Makefile' | grep '^+[a-zA-Z].*:' | sed 's/^+//'
```

### Phase 4: Update GitHub Workflows (if --scope includes workflows)

For each workflow in `.github/workflows/`:

1. **Verify referenced paths**: Ensure all paths in `paths:`, `paths-ignore:`, and script steps exist
2. **Update test commands**: If Makefile targets changed, update workflow steps
3. **Check action versions**: Flag outdated `uses:` action versions against each action's latest release
4. **Sync trigger branches**: Verify branch names in `on.push.branches` match actual branches
5. **Update matrix strategies**: If new plugins were added, update any matrix-based test jobs
6. **Validate secrets/permissions**: Ensure `permissions:` blocks match what steps actually need

### Phase 5: Update Claude Hooks (if present)

If `.claude/hooks/` exists:

1. **Verify hook scripts exist** at referenced paths
2. **Update any hardcoded paths** that were renamed
3. **Check hook configuration** in `.claude/settings.json` matches available hooks

### Phase 6: Improve the Pipeline (if --scope includes improvements)

```bash
uv tool run --with pyyaml python \
  "${CLAUDE_PLUGIN_ROOT}/scripts/ci_improvements.py" . --history --discover
```

The scan reports weaknesses in the workflows, jobs that keep failing or run
long, tools that would close a gap, and tools its catalog does not know. It
never installs or edits anything. Without `gh` or a network it says what it
could not check, and the rest still holds.

**Intent**: the pipeline catches more, or answers sooner, and each addition
is worth its running time.

**Constraints**:

- Run a tool on the project before proposing it, and report what it found.
  A suggestion is only a lead.
- A tool the catalog does not know is unvetted, and stars can be bought.
  Pass it through `Skill(imbue:dependency-verification)` before running it.
- Pin what you add to an exact version, or a commit for a third-party
  action.
- A new check starts green. Fix what it finds, or start it advisory and say
  when it becomes a gate.
- Find what makes a slow job slow before changing it. Do not drop or skip
  tests to save time.

Record what the project turns down in `.github/ci-improvements.json`, with
the reason, and it is not suggested again. The key is a tool, a kind of
check such as `mutation`, a finding, or a finding in one file:

```json
{"declined": {"cargo-nextest": "we rely on doctests",
              "no-timeout:release.yml": "waits for a person"}}
```

To have CI look by itself, copy the four `ci_*` files from the plugin's
`scripts/` folder into the project, because a runner has no plugins. Then
add a weekly workflow that runs the script with `contents: read` and
`actions: read` and appends the report to `$GITHUB_STEP_SUMMARY`. The
night-market repository's own `ci-improvements.yml` is an example.

### Phase 7: Review and Apply

Present a summary table of all proposed changes:

```markdown
## Proposed CI/CD Updates

| File | Change | Reason |
|------|--------|--------|
| .github/workflows/security.yml | Update checkout to its latest major | Outdated action |
| .pre-commit-config.yaml | Fix script path | File renamed in abc123 |

### Files Modified in Change Window
(list of key changes that drove these updates)
```

If `--dry-run`: stop here and show the summary.
Otherwise: apply changes and show the diff.

## Examples

```bash
# Standard update (auto-detect change window)
/update-ci

# Only update GitHub workflows
/update-ci --scope workflows

# Check what would change since a specific commit
/update-ci --since abc1234 --dry-run

# Update based on last 2 weeks of changes
/update-ci --since "14 days ago"

# Only update pre-commit hooks
/update-ci --scope hooks

# Only look for ways to improve the pipeline
/update-ci --scope improvements --dry-run
```

## Exit Criteria

- [ ] Each path, script and `make` target a workflow or hook names exists
- [ ] The improvement scan ran, and each finding was applied, declined with
      a reason, or named as open
- [ ] Each tool added was run on the project first, with its output reported
- [ ] `actionlint` exits 0 on the changed workflows

## See Also

- `/fix-workflow` - Retrospective analysis of workflow efficiency
- `/update-docs` - Update project documentation
- `/update-dependencies` - Update project dependencies
