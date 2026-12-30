# Pensive Plugin Makefile
# Code review and quality analysis tools
#
# Uses shared Make includes from abstract plugin for DRY compliance

.PHONY: all ci clean coverage coverage-check debug-variables demo-bug-review demo-makefile-review \
	demo-pensive-commands demo-refine-code demo-rust-review demo-skill-history demo-skill-review \
	demo-skills deps-outdated deps-update dev dev-install help install mutation-test plugin-check \
	quality-check status test test-architecture-review test-bug-review test-edge-case test-file \
	test-full-review test-integration test-makefile-review test-parallel test-pattern \
	test-refine-code test-rust-review test-skill-history test-skill-review test-structure \
	test-test-review demo-performance-review test-performance-review

# Plugin-specific variables (must be before include)
SRC_DIRS := src tests
MYPY_TARGETS := src/
BANDIT_TARGETS := src/
COV_DIRS := src
PYTEST_TARGETS := tests/
TEST_UNIT_ARGS := -v -m unit

# Include shared configuration from abstract plugin
ABSTRACT_DIR := ../abstract
include $(ABSTRACT_DIR)/config/make/common.mk
include $(ABSTRACT_DIR)/config/make/python.mk

# Prevent parallel execution for targets that share resources

# ---------- Help ----------
help: ## Show this help message
	@echo "Pensive Plugin - Make Targets"
	@echo "=============================="
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# Default target
all: test lint ## Run tests and linting

# ---------- Testing ----------
test: ## Run all tests
	$(PYTEST) $(PYTEST_TARGETS) -v

test-integration: ## Run only integration tests
	@$(call pytest_selection,-v -m integration)

test-edge-case: ## Run edge case tests
	@$(call pytest_selection,-v -m edge_case)

coverage: ## Run tests with coverage report
	$(PYTEST) --cov=pensive --cov-report=html --cov-report=term-missing

coverage-check: ## Check coverage meets 85% threshold
	$(PYTEST) --cov=pensive --cov-fail-under=85 --cov-report=term-missing

test-parallel: ## Run tests in parallel
	$(PYTEST) -n auto -v

test-file: ## Run specific test file (FILE=path)
	@if [ -z "$(FILE)" ]; then echo "Usage: make test-file FILE=path/to/test.py"; exit 1; fi
	$(PYTEST) -v "$(FILE)"

test-pattern: ## Run tests matching pattern (PATTERN=name)
	@if [ -z "$(PATTERN)" ]; then echo "Usage: make test-pattern PATTERN=test_name"; exit 1; fi
	$(PYTEST) -v -k "$(PATTERN)"

# ---------- Code Quality ----------
quality-check: format-check lint type-check coverage-check ## Run all quality checks
	@echo "All quality checks passed!"

# ---------- Installation ----------
dev-install: ## Install in development mode
	$(UV) sync --group dev

install: ## Install for production
	$(UV) pip install .

# ---------- Analysis ----------

mutation-test: ## Run mutation testing
	$(MUTMUT) run --paths-to-mutate src/

test-structure: ## Verify test structure
	@echo "Checking test structure..."
	@echo "Test files: $$(find tests/ -name 'test_*.py' | wc -l)"
	@echo "Test functions: $$(grep -r 'def test_' tests/ | wc -l)"
	@echo "Test classes: $$(grep -r 'class Test' tests/ | wc -l)"

# ---------- Dependencies ----------
deps-update: ## Update dependencies
	$(UV) sync --group dev --upgrade

deps-outdated: ## Check for outdated dependencies
	$(UV) pip list --outdated

# ---------- Workflows ----------
dev: format lint test-unit ## Quick development loop

ci: format-check lint type-check security coverage-check ## Full CI pipeline
	@echo "CI pipeline completed successfully!"

# ---------- Maintenance ----------
status: ## Show project overview
	@echo "Pensive Plugin Status:"
	@echo "Skills: $$(find skills/ -name 'SKILL.md' 2>/dev/null | wc -l)"
	@echo "Tests:  $$(find tests/ -name 'test_*.py' 2>/dev/null | wc -l)"
	@echo "Source: $$(find src/ -name '*.py' 2>/dev/null | wc -l) Python files"

# ---------- Demo/Dogfood Targets ----------
demo-makefile-review: ## Demo Makefile review on this plugin's Makefile
	@echo "=== Pensive Makefile Review Demo ==="
	@echo "Demonstrating the makefile-review command on this Makefile..."
	@echo ""
	@echo "Step 1: Structure Check"
	@echo "Targets defined: $$(grep -cE '^[a-zA-Z_-]+:' Makefile)"
	@echo "PHONY declarations: $$(grep -c '.PHONY' Makefile)"
	@echo "Has help target: $$(grep -q '^help:' Makefile && echo 'yes' || echo 'no')"
	@echo ""
	@echo "Step 2: Pattern Analysis"
	@out=$$(grep -E '^[[:space:]]*\$$\(MAKE\)' Makefile) || out=""; \
	if [ -n "$$out" ]; then printf '%s\n' "$$out" | sed -n '1,5p'; \
	else echo "  (no recursive make calls)"; fi
	@echo ""
	@echo "Step 3: Quality Checks"
	@echo "Recipe shell: $(SHELL) $(.SHELLFLAGS) (set by the shared includes)"
	@echo "Tab indentation: $$(awk '/^\t/{n++} END{print n+0}' Makefile) recipe lines"
	@echo ""
	@echo "Makefile review demo complete. Use /pensive:makefile-review for full analysis."

demo-bug-review: ## Demo bug review on pensive source code
	@echo "=== Pensive Bug Review Demo ==="
	@echo "Demonstrating bug-review skill on pensive skills..."
	@echo ""
	@echo "Step 1: File Inventory"
	@find skills/ -name "*.md" -type f | sed -n '1,10p'
	@echo ""
	@echo "Step 2: Pattern Scanning"
	@echo "TODO comments: $$(grep -r 'TODO' skills/ 2>/dev/null | wc -l)"
	@echo "FIXME comments: $$(grep -r 'FIXME' skills/ 2>/dev/null | wc -l)"
	@echo "Error patterns: $$(grep -r 'error\|Error\|ERROR' skills/ 2>/dev/null | wc -l)"
	@echo ""
	@echo "Step 3: Validation Check"
	@for skill in skills/*/SKILL.md; do \
		grep -q "## When to Use" "$$skill" || echo "  Missing usage: $$skill"; \
	done
	@echo ""
	@echo "Bug review demo complete. Use /pensive:bug-review for full analysis."

demo-skills: ## Validate pensive skill structure
	@echo "=== Pensive Skills Demo ==="
	@echo "Available review skills:"
	@for skill in skills/*/SKILL.md; do \
		name=$$(sed -n '1,10s/^name:[[:space:]]*//p' "$$skill"); \
		echo "  - $$name"; \
	done
	@echo ""
	@echo "Skill coverage:"
	@fail=0; for skill in api-review-playbook bug-review-playbook unified-review-playbook test-review-playbook rust-review-playbook; do \
		if [ -f "skills/$$skill/SKILL.md" ]; then \
			printf '  %-16s [OK]\n' "$$skill:"; \
		else \
			printf '  %-16s [X]\n' "$$skill:"; fail=1; \
		fi; \
	done; exit $$fail

plugin-check: demo-makefile-review demo-bug-review demo-skills ## Run all demo workflows
	@echo ""
	@echo "=== Pensive Plugin Check Complete ==="

# Include local overrides if they exist (before catch-all rule)
Makefile.local:;
-include Makefile.local

demo-refine-code: ## List the longest files and repeated function names
	@echo "=== Pensive Code Refinement Candidates ==="
	@echo ""
	@echo "Analyzing pensive source for refinement candidates..."
	@echo "Files by complexity (lines):"
	@find src/ -name "*.py" -exec wc -l {} \; 2>/dev/null | sort -rn | head -5 | \
		awk '{if($$1>200) printf "  [REVIEW] %s (%d lines)\n", $$2, $$1; else printf "  [OK] %s (%d lines)\n", $$2, $$1}'
	@echo ""
	@echo "Duplicate patterns:"
	@out=$$(grep -rn 'def ' src/ 2>/dev/null | awk -F: '{print $$3}' | sort | uniq -d); \
	if [ -n "$$out" ]; then printf '%s\n' "$$out" | sed -n '1,5p'; \
	else echo "  (none found)"; fi
	@echo ""
	@echo "Use /pensive:refine-code for full analysis."

demo-skill-history: ## Demo recent skill executions from the local log store (LIVE)
	@echo "=== Pensive Skill History Demo (LIVE) ==="
	@python3 -m scripts.skill_history --last 7d --limit 10

demo-skill-review: ## Demo skill execution metrics from the local log store (LIVE)
	@echo "=== Pensive Skill Review Demo (LIVE) ==="
	@python3 scripts/skill_review.py --recommendations --top 10

demo-rust-review: ## Scan a small Rust file with the review pre-pass (LIVE)
	@echo "=== Pensive rust-review Demo (LIVE) ==="
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	printf '%s\n' 'pub fn first(xs: &[u8]) -> u8 {' '    unsafe { *xs.as_ptr() }' '}' '' \
		'pub fn parse(s: &str) -> u32 {' '    s.parse().unwrap()' '}' > "$$tmp/demo.rs"; \
	cat "$$tmp/demo.rs"; echo ""; \
	$(UV_RUN) python scripts/review_prepass.py rust "$$tmp/demo.rs" --root "$$tmp"

demo-pensive-commands: demo-bug-review demo-makefile-review demo-performance-review demo-refine-code demo-rust-review demo-skill-history demo-skill-review ## Run every live command demo
	@echo ""
	@echo "=== Pensive command demos complete ==="

test-full-review: ## Test full-review command (runs all review tests)
	$(PYTEST) $(PYTEST_TARGETS) -v --tb=short

test-architecture-review: ## Test architecture-review command (runs its lens contract tests)
	$(PYTEST) tests/skills/test_ceremony_audit.py -v

test-bug-review: ## Test bug-review command (runs its lens contract tests)
	$(PYTEST) tests/skills/test_change_lenses.py -v

test-rust-review: ## Test rust-review command (runs Rust review tests)
	$(PYTEST) tests/skills/test_rust_review_*.py -v

test-test-review: ## Test test-review command (runs test review tests)
	$(PYTEST) tests/skills/test_test_review_content.py -v

test-makefile-review: ## Test makefile-review command (runs its skill contract tests)
	$(PYTEST) tests/unit/skills/test_makefile_review.py -v

test-refine-code: ## Test code refinement (runs refinement tests)
	$(PYTEST) tests/test_code_refinement.py -v

test-skill-history: ## Test the skill-history script
	$(PYTEST) tests/unit/test_skill_history.py -v

test-skill-review: ## Test the skill-review metrics script
	$(PYTEST) tests/unit/test_skill_review.py -v

# ---------------------------------------------------------------------------
# performance-review: AST-based time/space complexity hotspot detection.
# Demo dogfoods on pensive's own source. Test target uses --no-cov (slice).
# ---------------------------------------------------------------------------

demo-performance-review: ## Demo: scan pensive's own source for complexity hotspots (LIVE)
	@$(UV_RUN) python scripts/perf_review_demo.py

test-performance-review: ## Test the performance-review skill
	$(PYTEST) tests/skills/test_performance_review.py -v --no-cov
