# Minister Plugin Makefile
# Project and initiative tracking for development workflows
#
# Uses shared Make includes from abstract plugin for DRY compliance

.PHONY: ci clean debug-variables demo-create-issue demo-initiatives demo-skills demo-tracking deps \
	help install-hooks mutation-test plugin-check status test test-bdd test-create-issue \
	test-integration test-update-labels demo-minister-commands

# Plugin-specific variables (must be before include)
SRC_DIRS := src tests scripts
COV_DIRS := src/minister
MYPY_TARGETS := src/
BANDIT_TARGETS := src/
TEST_UNIT_TARGETS := tests/unit/
TEST_UNIT_ARGS := -v

# Include shared configuration from abstract plugin
ABSTRACT_DIR := ../abstract
include $(ABSTRACT_DIR)/config/make/common.mk
include $(ABSTRACT_DIR)/config/make/python.mk

# Default target
help: ## Show this help message
	@echo "Minister Plugin - Make Targets"
	@echo "==============================="
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# ---------- Dependencies ----------
deps: ## Install and sync dependencies
	$(UV) sync

# ---------- Testing ----------
test: ## Run all tests
	$(PYTEST) tests/ -v

test-integration: ## Run integration tests only
	$(PYTEST) tests/integration/ -v

test-bdd: ## Run BDD scenario tests
	$(PYTEST) tests/bdd/ -v

# ---------- CI ----------
ci: lint type-check test ## Run CI pipeline
	@echo "CI pipeline completed!"

# ---------- Maintenance ----------
status: ## Show project overview
	@echo "Minister Plugin Status:"
	@echo "Skills:   $$(find skills/ -name 'SKILL.md' 2>/dev/null | wc -l)"
	@echo "Commands: $$(find commands/ -maxdepth 1 -name '*.md' 2>/dev/null | wc -l)"
	@echo "Source:   $$(find src/ -name '*.py' 2>/dev/null | wc -l) Python files"
	@echo "Tests:    $$(find tests/ -name 'test_*.py' 2>/dev/null | wc -l)"

install-hooks: ## Install pre-commit hooks
	@echo "Installing pre-commit hooks..."
	@top=$$(git rev-parse --show-toplevel 2>/dev/null) || { echo "Not inside a git repository"; exit 1; }; \
	if [ -f "$$top/.pre-commit-config.yaml" ]; then \
		cd "$$top" && $(UV_RUN) pre-commit install; \
	else \
		echo "No .pre-commit-config.yaml at $$top"; exit 1; \
	fi

# ---------- Advanced Testing ----------
mutation-test: ## Run mutation testing
	$(MUTMUT) run --paths-to-mutate src/minister --tests-dir tests/

# ---------- Demo/Dogfood Targets ----------
demo-tracking: ## Record two tasks in a temporary tracker and report on them (LIVE)
	@echo "=== Minister tracking Demo (LIVE) ==="
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	export CLAUDE_PLUGIN_DATA="$$tmp"; track="python3 scripts/tracker.py"; \
	$$track add --id login-1 --title "Fix the login bug" --initiative Reliability \
		--phase "Planning/Ongoing" --priority High --owner demo --effort 2 --due 2030-01-15; \
	$$track add --id docs-1 --title "Document the login flow" --initiative Docs \
		--phase "Planning/Ongoing" --priority Medium --owner demo --effort 1 --due 2030-02-01; \
	$$track status

demo-initiatives: ## Demo initiative management
	@echo "=== Minister Initiatives Demo ==="
	@echo "Demonstrating initiative tracking..."
	@echo ""
	@echo "Step 1: Test structure"
	@echo "Unit tests: $$(find tests/unit -name 'test_*.py' 2>/dev/null | wc -l)"
	@echo "Integration tests: $$(find tests/integration -name 'test_*.py' 2>/dev/null | wc -l)"
	@echo "BDD scenarios: $$(find tests/bdd -name 'test_*.py' 2>/dev/null | wc -l)"
	@echo ""
	@echo "Step 2: Data directory"
	@out=$$(ls data/ 2>/dev/null) || out=""; \
	if [ -n "$$out" ]; then printf '%s\n' "$$out" | sed -n '1,5p'; \
	else echo "  (no data files)"; fi
	@echo ""
	@echo "Initiatives demo complete."

demo-skills: ## Validate minister skill structure
	@echo "=== Minister Skills Demo ==="
	@echo "Project management skills:"
	@for skill in skills/*/SKILL.md; do \
		name=$$(sed -n '1,10s/^name:[[:space:]]*//p' "$$skill"); \
		echo "  - $$name"; \
	done
	@echo ""
	@echo "Commands:"
	@find commands/ -maxdepth 1 -name "*.md" 2>/dev/null | wc -l | xargs -I{} echo "  {} commands defined"

plugin-check: demo-tracking demo-initiatives demo-skills status ## Run all demo workflows
	@echo ""
	@echo "=== Minister Plugin Check Complete ==="

# Include local overrides if they exist (before catch-all rule)
Makefile.local:;
-include Makefile.local

demo-create-issue: demo-tracking ## Record a task the way /create-issue does (LIVE)

demo-minister-commands: demo-create-issue ## Run every live command demo
	@echo ""
	@echo "=== Minister command demos complete ==="

test-create-issue: ## Test /create-issue (runs the project tracker's tests)
	$(PYTEST) tests/unit/test_project_tracker_cli.py tests/unit/test_project_tracker_corrupt_file.py tests/unit/test_project_tracker_init_persistence.py tests/unit/test_project_tracker_metrics.py tests/unit/test_project_tracker_output.py tests/unit/test_project_tracker_save.py tests/unit/test_project_tracker_tasks.py -v --no-cov

test-update-labels: ## Test update-labels command (runs related unit tests)
	@$(call pytest_selection,tests/ -v -k "update_labels")
