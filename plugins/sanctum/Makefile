# Sanctum Plugin Makefile
# Git workflow management, commits, and PR preparation
#
# Uses shared Make includes from abstract plugin for DRY compliance

.PHONY: ci-build ci-test clean debug-variables demo-commit demo-git-workspace demo-merge-docs \
	demo-pr-prep demo-skills demo-update-ci demo-update-plugins demo-update-version deps docs help install \
	install-hooks plugin-check profile-test qa quick-check status test test-all test-bdd \
	test-commit-msg test-cov test-do-issue test-fix-pr test-git test-git-catchup test-integration \
	test-merge-docs test-pr test-pr-review test-prepare-pr test-update-docs test-update-plugins \
	test-update-ci test-update-readme test-update-version watch-test demo-sanctum-commands validate-structure

# Plugin-specific variables
SRC_DIRS ?= src tests
RUFF_TARGETS := .
MYPY_TARGETS := src/
BANDIT_TARGETS := src/
COV_DIRS := src/sanctum
PYTEST_TARGETS := .
TEST_UNIT_ARGS := -m "unit or not integration"

# Include shared configuration from abstract plugin
ABSTRACT_DIR := ../abstract
include $(ABSTRACT_DIR)/config/make/common.mk
CLEAN_EXTRA := security-report.json junit.xml
include $(ABSTRACT_DIR)/config/make/python.mk

# Prevent parallel execution for targets that share resources

# Default target
help: ## Show this help message
	@echo "Sanctum Plugin - Make Targets"
	@echo "=============================="
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# ---------- Installation ----------
install: ## Install development dependencies
	$(UV) sync --dev

deps: ## Sync dependencies
	$(UV) sync

# ---------- Testing ----------
test: ## Run all tests
	$(PYTEST)

test-integration: ## Run only integration tests
	$(PYTEST) -m "integration"

test-all: ## Run all tests with detailed output
	$(PYTEST) -v --tb=short

test-cov: ## Run tests with coverage report
	$(PYTEST) --cov=src/sanctum --cov-report=term-missing --cov-report=html

test-bdd: ## Run BDD-style tests
	$(PYTEST) -m "bdd" -v

test-git: ## Run Git-related tests
	$(PYTEST) -k "git" -v

# ---------- Code Quality ----------
qa: lint type-check test-cov ## Run all quality assurance checks

# ---------- CI/CD ----------
ci-test: ## Run tests in CI mode
	$(PYTEST) --cov=src/sanctum --cov-report=xml --cov-report=term --junit-xml=junit.xml

ci-build: ## Build package for CI
	$(UV) build

# ---------- Development Helpers ----------
watch-test: ## Watch for changes and run tests
	@if $(UV_RUN) python -c "import pytest_watch" 2>/dev/null; then \
		$(UV_RUN) pytest-watch -- tests/; \
	else \
		echo "Not applicable: pytest-watch is not installed"; \
	fi

quick-check: ## Run quick lint and test checks
	@echo "Running quick checks..."
	$(RUFF) check . --quiet
	$(PYTEST) -x -q

profile-test: ## Profile test execution
	@if $(UV_RUN) python -c "import pytest_profiling" 2>/dev/null; then \
		$(PYTEST) --profile --profile-svg; \
	else \
		echo "Not applicable: pytest-profiling is not installed"; \
	fi

docs: ## Generate documentation
	@echo "Documentation is in markdown files in the docs/ directory"

install-hooks: ## Install pre-commit hooks
	@echo "Installing pre-commit hooks..."
	@top=$$(git rev-parse --show-toplevel 2>/dev/null) || { echo "Not inside a git repository"; exit 1; }; \
	if [ -f "$$top/.pre-commit-config.yaml" ]; then \
		cd "$$top" && $(UV_RUN) pre-commit install; \
	else \
		echo "No .pre-commit-config.yaml at $$top"; exit 1; \
	fi

# ---------- Maintenance ----------
status: ## Show project overview
	@echo "Sanctum Plugin Status:"
	@echo "Skills:   $$(find skills/ -name 'SKILL.md' 2>/dev/null | wc -l)"
	@echo "Commands: $$(find commands/ -maxdepth 1 -name '*.md' 2>/dev/null | wc -l)"
	@echo "Agents:   $$(find agents/ -name '*.md' 2>/dev/null | wc -l)"
	@echo "Tests:    $$(find tests/ -name 'test_*.py' 2>/dev/null | wc -l)"

# ---------- Demo/Dogfood Targets ----------
demo-commit: ## Demo commit message generation workflow
	@echo "=== Sanctum Commit Demo ==="
	@echo "Demonstrating commit-messages skill workflow..."
	@echo ""
	@echo "Step 1: Gather context"
	@out=$$(git status --short) || out=""; \
	if [ -n "$$out" ]; then printf '%s\n' "$$out" | sed -n '1,10p'; \
	else echo "(no changes)"; fi
	@echo ""
	@echo "Step 2: Analyze changes"
	@out=$$(git diff --stat HEAD 2>/dev/null) || out=""; \
	if [ -n "$$out" ]; then printf '%s\n' "$$out" | sed -n '1,10p'; \
	else echo "(no staged changes)"; fi
	@echo ""
	@echo "Step 3: Generate commit message format"
	@echo "  Type: feat|fix|docs|style|refactor|test|chore"
	@echo "  Scope: (optional component)"
	@echo "  Subject: imperative mood, no period"
	@echo ""
	@echo "Example: feat(skills): add commit message generation"
	@echo ""
	@echo "Commit demo complete. Use /sanctum:commit-msg for full workflow."

demo-pr-prep: ## Demo PR preparation workflow
	@echo "=== Sanctum PR Prep Demo ==="
	@echo "Demonstrating pr-prep skill workflow..."
	@echo ""
	@echo "Step 1: Branch analysis"
	@git rev-parse --abbrev-ref HEAD
	@git log --oneline -5
	@echo ""
	@echo "Step 2: Change summary"
	@out=$$(git diff --stat HEAD~3..HEAD 2>/dev/null) \
		|| out=$$(git diff --stat HEAD~1..HEAD 2>/dev/null) \
		|| out="(no commit history to summarize)"; \
	printf '%s\n' "$$out" | sed -n '1,10p'
	@echo ""
	@echo "Step 3: PR template structure"
	@echo "  ## Summary"
	@echo "  ## Changes"
	@echo "  ## Test Plan"
	@echo "  ## Checklist"
	@echo ""
	@echo "PR prep demo complete. Use /sanctum:pr for full workflow."

demo-git-workspace: ## Demo git workspace review
	@echo "=== Sanctum Git Workspace Demo ==="
	@echo "Demonstrating git-workspace-review skill..."
	@echo ""
	@echo "Repository state:"
	@git status -sb
	@echo ""
	@echo "Recent activity:"
	@git log --oneline -n 10 --since="1 week ago" || git log --oneline -n 5
	@echo ""
	@echo "Branches:"
	@out=$$(git branch -a 2>/dev/null) || out="(branch listing unavailable)"; \
	printf '%s\n' "$$out" | sed -n '1,10p'
	@echo ""
	@echo "Git workspace demo complete. Use sanctum:git-workspace-review for full analysis."

demo-skills: ## Validate sanctum skill structure
	@echo "=== Sanctum Skills Demo ==="
	@echo "Git workflow skills:"
	@for skill in skills/*/SKILL.md; do \
		name=$$(sed -n '1,10s/^name:[[:space:]]*//p' "$$skill"); \
		echo "  - $$name"; \
	done
	@echo ""
	@echo "Skill coverage:"
	@fail=0; for skill in commit-messages pr-prep git-workspace-review doc-updates version-updates; do \
		if [ -f "skills/$$skill/SKILL.md" ]; then \
			printf '  %-21s [OK]\n' "$$skill:"; \
		else \
			printf '  %-21s [X]\n' "$$skill:"; fail=1; \
		fi; \
	done; exit $$fail

validate-structure: ## Check plugin.json paths and agent, skill, command frontmatter (PLUGIN=dir)
	$(UV_RUN) python -m sanctum.validators $(or $(PLUGIN),.)

plugin-check: demo-commit demo-pr-prep demo-git-workspace demo-skills ## Run all demo workflows
	@echo ""
	@echo "=== Sanctum Plugin Check Complete ==="

# Include local overrides if they exist (before catch-all rule)
Makefile.local:;
-include Makefile.local

demo-merge-docs: ## Plan where the parts of a sample report would go (LIVE)
	@echo "=== Sanctum merge-docs Demo (LIVE) ==="
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	mkdir "$$tmp/docs"; \
	printf '%s\n' '# Cache Guide' '' 'How the cache stores entries.' > "$$tmp/docs/cache-guide.md"; \
	printf '%s\n' '# Audit' '' '## Cache findings' '' \
		'The cache stores entries without an expiry, and three callers rely on it.' \
		'- `cache.py:40` never evicts' '- `api.py:12` reads a stale entry' '' \
		'## Action items' '' '- [ ] Add an expiry to every cache entry' \
		'- [ ] Log each eviction' > "$$tmp/AUDIT_REPORT.md"; \
	cd "$$tmp" && python3 "$(CURDIR)/scripts/consolidation_planner.py" plan AUDIT_REPORT.md --docs-dir docs

demo-update-ci: ## Scan this repository's pipeline for improvements (LIVE, offline)
	@echo "=== Sanctum update-ci Demo (LIVE) ==="
	$(UV_RUN) python scripts/ci_improvements.py ../..

demo-update-plugins: ## Compare sanctum's registrations with its files (LIVE)
	@echo "=== Sanctum update-plugins Demo (LIVE) ==="
	@# No such store: the audit would also list the captures waiting in yours.
	@MEMORY_PALACE_DATA_DIR=/nonexistent CLAUDE_CONFIG_DIR=/nonexistent \
		$(UV_RUN) python scripts/update_plugin_registrations.py --plugins-root .. sanctum

demo-update-version: ## Preview a version bump of this plugin (LIVE)
	@echo "=== Sanctum update-version Demo (LIVE) ==="
	$(UV_RUN) python scripts/update_versions.py 99.0.0 --dry-run --root .

demo-sanctum-commands: demo-merge-docs demo-update-ci demo-update-plugins demo-update-version ## Run every live command demo
	@echo ""
	@echo "=== Sanctum command demos complete ==="

test-update-ci: ## Test update-ci command (runs the command and scan tests)
	$(PYTEST) tests/test_update_ci_command.py tests/test_ci_improvements.py -v

test-git-catchup: ## Test git-catchup command (runs git workspace tests)
	$(PYTEST) tests/test_git_workspace_review.py -v

test-commit-msg: ## Test commit-msg command (runs commit message tests)
	$(PYTEST) tests/test_commit_messages.py -v

test-do-issue: ## Test do-issue command (runs do-issue tests)
	$(PYTEST) tests/test_do_issue.py -v

test-fix-pr: ## Test fix-pr command (runs fix-pr war room tests)
	$(PYTEST) tests/test_fix_pr_war_room.py -v

test-pr: ## Run the PR prep and review workflow tests
	$(PYTEST) tests/test_pr_prep.py tests/test_pr_review_workflow.py -v

test-update-docs: ## Test update-docs command (runs doc update workflow tests)
	$(PYTEST) tests/test_doc_updates_workflow.py -v

test-update-readme: ## Test update-readme command (runs doc update workflow tests)
	$(PYTEST) tests/ -v -k "readme"

test-pr-review: ## Test pr-review command (runs PR review tests)
	$(PYTEST) tests/test_pr_review_workflow.py tests/test_pr_review_war_room.py -v

test-prepare-pr: ## Test prepare-pr command (runs PR prep tests)
	$(PYTEST) tests/test_pr_prep.py -v

test-merge-docs: ## Test merge-docs command (runs doc-consolidation tests)
	$(PYTEST) tests/test_consolidation_planner.py -v

test-update-plugins: ## Test update-plugins command (runs plugin registration tests)
	$(PYTEST) tests/test_update_plugin_registrations_*.py -v

test-update-version: ## Test update-version command (runs version update tests)
	$(PYTEST) tests/test_update_versions.py -v
