# Egregore Plugin Makefile
# Autonomous agent orchestrator

.PHONY: demo-egregore-commands check clean debug-variables demo-egregore demo-loop demo-skills deps fix help plugin-check \
	status test test-egregore test-loop test-summon demo-summon test-install-watchdog \
	test-dismiss demo-dismiss

# Plugin-specific variables (must be before include)
SRC_DIRS := scripts tests
RUFF_TARGETS := scripts/ tests/
MYPY_TARGETS := scripts/
BANDIT_TARGETS := scripts/
COV_DIRS := scripts
PYTEST_TARGETS := tests/

ABSTRACT_DIR := ../abstract
include $(ABSTRACT_DIR)/config/make/common.mk
include $(ABSTRACT_DIR)/config/make/python.mk

# Note: lint, format, type-check, typecheck, security, test-unit,
# test-coverage, test-quick are provided by python.mk

help: ## Show this help message
	@echo "Egregore Plugin - Make Targets"
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

deps: ## Install dependencies
	$(UV) sync

fix: ## Auto-fix lint issues
	$(RUFF) check --fix $(RUFF_TARGETS)

test: ## Run tests
	$(PYTEST) $(PYTEST_TARGETS) -v --tb=short

check: lint type-check test ## Run all checks
	@echo "All checks passed!"

status: ## Show project overview
	@echo "Egregore Plugin Status:"
	@echo "Skills:   $$(find skills/ -name 'SKILL.md' 2>/dev/null | wc -l)"
	@echo "Commands: $$(find commands/ -maxdepth 1 -name '*.md' 2>/dev/null | wc -l)"
	@echo "Agents:   $$(find agents/ -name '*.md' 2>/dev/null | wc -l)"
	@echo "Tests:    $$(find tests/ -name 'test_*.py' 2>/dev/null | wc -l)"

demo-skills: ## Validate egregore skill structure
	@echo "=== Egregore Skills Demo ==="
	@for skill in skills/*/SKILL.md; do \
		name=$$(sed -n '1,10s/^name:[[:space:]]*//p' "$$skill"); \
		echo "  - $$name"; \
	done

demo-egregore: ## List egregore's commands, agents and scripts
	@echo "=== Egregore Contents ==="
	@echo ""
	@echo "Commands:"
	@for cmd in commands/*.md; do \
		name=$$(basename "$$cmd" .md); \
		echo "  /$$name"; \
	done
	@echo ""
	@echo "Agents:"
	@for agent in agents/*.md; do \
		name=$$(basename "$$agent" .md); \
		echo "  $$name"; \
	done
	@echo ""
	@echo "Scripts:"
	@find scripts/ -name "*.py" 2>/dev/null | wc -l | xargs -I{} echo "  {} Python scripts"
	@echo ""
	@echo "Use /egregore:summon to start the orchestrator."

demo-loop: demo-summon ## Walk one work item through the loop's manifest (LIVE)

test-egregore: ## Test egregore core functionality
	$(PYTEST) $(PYTEST_TARGETS) -v -k "manifest" --tb=short

test-loop: ## Test the egregore night-run loop and manifest
	$(PYTEST) tests/test_night_run.py tests/test_manifest.py -v --tb=short

plugin-check: demo-skills demo-egregore demo-loop status ## Run all demo workflows
	@echo ""
	@echo "=== Egregore Plugin Check Complete ==="

Makefile.local:;
-include Makefile.local

test-summon: ## Test /summon (runs the tests of budget.py, manifest.py, night_run.py)
	$(UV_RUN) pytest tests/test_budget.py tests/test_budget_status_command.py tests/test_manifest.py tests/test_manifest_cli.py tests/test_manifest_utils.py tests/test_night_run.py tests/test_night_run_cli.py tests/test_night_run_e2e.py tests/test_night_run_git.py tests/test_night_run_metering.py -v --no-cov

demo-summon: ## Queue two work items, pick one and advance it, in a temporary folder (LIVE)
	@echo "=== Egregore summon Demo (LIVE) ==="
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	run="$(UV_RUN) python scripts/manifest.py --manifest $$tmp/manifest.json"; \
	$$run init --project-dir "$$tmp" --bounded >/dev/null; \
	$$run add --source prompt --ref "Fix the login bug" >/dev/null; \
	$$run add --source github-issue --ref "42" >/dev/null; \
	echo "Next item, of the two queued:"; $$run next; \
	$$run advance wrk_001 >/dev/null; \
	echo "The same item, one pipeline step later:"; $$run next

test-install-watchdog: ## Test /install-watchdog (runs the tests of the installer scripts)
	$(UV_RUN) pytest tests/test_watchdog_and_installers_shell_review.py -v --no-cov

test-dismiss: ## Test /dismiss (runs the tests of manifest.py and the loop stop)
	$(UV_RUN) pytest tests/test_manifest.py tests/test_manifest_cli.py tests/test_loop_stop.py -v --no-cov

demo-dismiss: ## Dismiss a run with one queued item, in a new temporary folder (LIVE)
	@echo "=== Egregore dismiss Demo (LIVE) ==="
	@set -e; tmp=$$(mktemp -d); echo "Demo folder, left for you to inspect: $$tmp"; \
	run="$(UV_RUN) python scripts/manifest.py --manifest $$tmp/manifest.json"; \
	$$run init --project-dir "$$tmp" >/dev/null; \
	$$run add --source prompt --ref "Fix the login bug" >/dev/null; \
	$$run dismiss; \
	echo "Next item after the dismissal:"; $$run next

demo-egregore-commands: demo-summon demo-dismiss ## Run every live command demo
