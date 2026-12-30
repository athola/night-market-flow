---
name: make-dogfood
description: Analyze and enhance Makefiles for complete functionality coverage with auto-generation capability
usage: /make-dogfood [--mode analyze|generate|apply] [--plugin <name>] [--dry-run] [--generate-makefiles] [--preflight-check] [--verbose]
---

# Makefile Dogfooding Command

Use the makefile-dogfooder script to analyze, test, and enhance Makefiles across the Night Market Flow project with thorough safety checks and auto-generation capabilities.

## When To Use

Use this command when you need to:
- Analyzing Makefile completeness
- Testing existing make targets
- Generating missing targets
- Preparing plugins for release
- Auditing Makefile coverage across plugins
- Creating Makefiles for plugins without them

## When NOT To Use

Avoid this command if:
- Writing initial Makefiles from scratch (use --generate-makefiles instead)
- Debugging specific build failures
- Creating custom build systems

## Parameters

- `--mode`: Operation mode (default: analyze)
  - `analyze`: Only analyze and report gaps (SAFE - no changes)
  - `generate`: Show generated targets without writing files
  - `apply`: Write targets to Makefiles (use with --dry-run first)

- `--plugin`: Restrict to specific plugin (e.g., `--plugin sanctum`)
  - Recommended: Test on one plugin before applying to all

- `--dry-run`: Preview changes without writing files (HIGHLY RECOMMENDED)
  - Always use this before applying changes for real
  - Shows what will be generated/modified

- `--generate-makefiles`: Generate Makefiles for plugins that don't have them
  - Follows attune:makefile-generation pattern
  - Auto-detects language (Python/Rust/TypeScript)
  - Creates standard targets for detected language

- `--preflight-check`: Run validation checks before processing
  - Validates directories exist
  - Checks write permissions
  - Detects git repository for rollback

- `--verbose`: Show detailed progress and error messages

- `--output`: Output format (text|json, default: text)

## Workflow

1. **Analyze.** The script reads each `commands/*.md`, and the SKILL.md
   files of the same plugin it hands over to, for the scripts they run.
   A command that runs one needs `demo-<command>` and `test-<command>`.
   A command that runs none is a prompt, with nothing for a target to run.
2. **Apply.** `--mode apply` writes the missing `test-<command>` targets
   whose script has a test file, and adds them to `.PHONY`. It writes no
   demo, because no template knows what input shows a tool at work.
3. **Write each missing demo by hand.** The report names the script to
   run. Give it a sample input or a temporary folder, so that the demo
   changes nothing of the user's.
4. **Run every new target and read its output.** A demo that exits 0 and
   shows an empty result has found a bug or needs a better sample.
5. **Analyze again** until these lines are gone from the report:
   `Missing`, `Print text only`, and `Say LIVE but run no tool`.

A command that must not run in a demo, such as one that installs a
service, goes under `no_live_demo` in
`data/makefile_target_catalog.yaml`, with the reason.

## Examples

```bash
# SAFE WORKFLOW (Recommended)

# 1. Analyze all plugins to see what's missing
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/makefile_dogfooder.py" --mode analyze

# 2. Generate for a single plugin (see what would be created)
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/makefile_dogfooder.py" --plugin sanctum --mode generate

# 3. Dry-run to preview changes
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/makefile_dogfooder.py" --plugin sanctum --mode apply --dry-run

# 4. Apply for real
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/makefile_dogfooder.py" --plugin sanctum --mode apply

# 5. Generate Makefiles for plugins missing them
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/makefile_dogfooder.py" --generate-makefiles --mode analyze

# 6. Bulk workflow with safety
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/makefile_dogfooder.py" --mode apply --dry-run  # Test all
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/makefile_dogfooder.py" --mode apply  # Apply all
```

## Safety

- `apply` first checks that the folders exist and can be written, and
  that git can undo the change
- `apply` asks before it writes, unless `--dry-run` is given
- A target that exists and runs something is left alone. A `test-*` rule
  that only prints text is replaced

## CRITICAL: Demo Target Philosophy

**Demo targets must run ACTUAL functionality. Echoing static information is not a demo.**

| ❌ BAD (Static/Informational) | ✅ GOOD (Live/Functional) |
|-------------------------------|---------------------------|
| `@echo "Skills: 5"` | `$(UV_RUN) python scripts/validator.py --scan` |
| `@find skills/ \| wc -l` | `$(UV_RUN) python scripts/cli.py analyze .` |
| `@echo "Feature: validation"` | `$(UV_RUN) python scripts/validator.py --target .` |

**Reference Pattern** (from ragentop project):
```makefile
demo-detection: build  ## Demonstrate agent session detection (LIVE)
	@echo "=== Agent Session Detection Demo (LIVE) ==="
	@./target/release/ragentop detect --verbose
```

This runs the actual tool and shows REAL output that users would see.

### Good Demo Targets:
- **Run plugin's own CLI tools** on itself (dogfooding)
- **Execute validators/analyzers** on the plugin's own code
- **Show real output** from actual tool invocations
- **Demonstrate user workflows** with live examples

### Bad Demo Targets:
- Echo static feature descriptions
- Count files with `find | wc -l`
- List directory contents
- Print hardcoded capability lists

## Output

For each plugin: the coverage of its script-backed commands, the missing
targets with the script each must run, and the targets that mislead.
`--output json` gives the same findings as data.

## See Also

- `Skill(pensive:unified-review-playbook)`, module
  `makefile-plugin-dogfood-checks`: how to review plugin Makefiles
- `make help` in a plugin folder: the targets of that plugin
