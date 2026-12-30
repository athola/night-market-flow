# Parseltongue Plugin Makefile
# Python development patterns and best practices
#
# Uses shared Make includes from abstract plugin for DRY compliance

.PHONY: all async-patterns-tests ci clean coverage coverage-check coverage-report debug-variables \
	demo-check-async demo-skills dev dev-install help install mutation-test plugin-check \
	quality-check status test test-analyze-tests test-async test-check-async test-duplicates \
	test-edge-case test-file test-fixtures test-integration test-parallel test-pattern test-perf \
	format-check test-performance test-run-profiler test-structure test-testing \
	testing-guidance-tests demo-parseltongue-commands demo-tests demo-coverage demo-lint

# Plugin-specific variables (must be before include)
SRC_DIRS := src/parseltongue tests
MYPY_TARGETS := src/parseltongue
BANDIT_TARGETS := src/parseltongue
COV_DIRS := src/parseltongue
PYTEST_TARGETS := tests/
TEST_UNIT_ARGS := -v -m unit

# Include shared configuration from abstract plugin
ABSTRACT_DIR := ../abstract
include $(ABSTRACT_DIR)/config/make/common.mk
CLEAN_EXTRA := bandit-report.json
include $(ABSTRACT_DIR)/config/make/python.mk

# ---------- Help ----------
help: ## Show this help message
	@echo "Parseltongue Plugin - Make Targets"
	@echo "==================================="
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# Default target
all: test lint ## Run tests and linting

# ---------- Testing ----------
test: ## Run all tests
	$(PYTEST) $(PYTEST_TARGETS) -v

test-integration: ## Run only integration tests
	@$(call pytest_selection,-v -m integration)

test-async: ## Run async-focused tests
	$(PYTEST) -v -m asyncio

test-performance: ## Run performance tests
	@$(call pytest_selection,-v -m performance --benchmark-only)

test-testing: ## Run testing-focused tests
	@$(call pytest_selection,-v -m testing)

test-edge-case: ## Run edge case tests
	@$(call pytest_selection,-v -m edge_case)

coverage: ## Run tests with coverage report
	$(PYTEST) --cov=src/parseltongue --cov-report=html --cov-report=term-missing

coverage-check: ## Check coverage meets 85% threshold
	$(PYTEST) --cov=src/parseltongue --cov-fail-under=85 --cov-report=term-missing

test-parallel: ## Run tests in parallel
	$(PYTEST) -n auto -v

test-file: ## Run specific test file (FILE=path)
	@if [ -z "$(FILE)" ]; then echo "Usage: make test-file FILE=path/to/test.py"; exit 1; fi
	$(PYTEST) -v "$(FILE)"

test-pattern: ## Run tests matching pattern (PATTERN=name)
	@if [ -z "$(PATTERN)" ]; then echo "Usage: make test-pattern PATTERN=test_name"; exit 1; fi
	$(PYTEST) -v -k "$(PATTERN)"

# ---------- Code Quality ----------
# Gates check and never rewrite: `format` would fix the tree before lint
# saw it, so committed violations passed and the tree came back modified.
quality-check: format-check lint type-check coverage-check ## Run all quality checks
	@echo "All quality checks passed!"

# ---------- Installation ----------
dev-install: ## Install in development mode
	$(UV) sync --group dev

install: ## Install for production
	$(UV) sync

# ---------- Category Tests ----------

async-patterns-tests: ## Run async pattern tests
	$(PYTEST) tests/test_async_patterns.py tests/test_*.py -k "async" -v

testing-guidance-tests: ## Run testing guidance tests
	$(PYTEST) tests/test_testing_guidance.py tests/test_*.py -k "testing" -v

# ---------- Analysis ----------

mutation-test: ## Run mutation testing
	$(MUTMUT) run --paths-to-mutate src/parseltongue --tests-dir tests/

test-structure: ## Verify test structure
	@echo "Checking test structure..."
	@echo "Test files: $$(find tests/ -name 'test_*.py' | wc -l)"
	@echo "Test functions: $$(grep -r 'def test_' tests/ | wc -l)"
	@echo "Test classes: $$(grep -r 'class Test' tests/ | wc -l)"

test-perf: ## Analyze test performance
	@echo "Analyzing test performance..."
	@# stdout is the collected test list, discarded; stderr carries both the
	@# timing and any collection error, so it stays. Timing a collection that
	@# failed is meaningless, so a failure fails the target.
	@time $(PYTEST) --collect-only -q > /dev/null
	@echo "Test collection completed"

test-duplicates: ## Check for duplicate test code
	@echo "Largest test files:"
	@find tests/ -name "*.py" -exec wc -l {} \; 2>/dev/null | sort -n | tail -10

test-fixtures: ## Validate test fixtures
	@$(UV_RUN) python -c "from tests.conftest import *; print('All fixtures imported successfully')"

coverage-report: ## Generate coverage report
	$(PYTEST) --cov=src/parseltongue --cov-report=html --cov-report=xml
	@echo "Coverage report generated in htmlcov/"

# ---------- Workflows ----------
dev: format lint test-unit ## Quick development loop

ci: format-check lint type-check security coverage-check ## Full CI pipeline
	@echo "CI pipeline completed successfully!"

# ---------- Maintenance ----------
status: ## Show project overview
	@echo "Parseltongue Plugin Status:"
	@echo "Skills: $$(find skills/ -name 'SKILL.md' 2>/dev/null | wc -l)"
	@echo "Tests:  $$(find tests/ -name 'test_*.py' 2>/dev/null | wc -l)"
	@echo "Source: $$(find src/ -name '*.py' 2>/dev/null | wc -l) Python files"

# ---------- Demo/Dogfood Targets (LIVE) ----------
demo-tests: ## Run tests to demonstrate testing patterns (LIVE)
	@echo "=== Parseltongue Testing Demo (LIVE) ==="
	@echo ""
	$(PYTEST) tests/ --tb=short -q --no-cov

demo-coverage: ## Run coverage analysis (LIVE)
	@echo "=== Parseltongue Coverage Demo (LIVE) ==="
	@echo ""
	@# Capture, then trim with sed, which reads to EOF: under pipefail
	@# `| head` fails a passing run once head closes the pipe early.
	@out=$$($(PYTEST) --cov=src/parseltongue --cov-report=term-missing -q 2>&1) || st=$$?; \
		printf '%s\n' "$$out" | sed -n '1,30p'; exit $${st:-0}

demo-lint: ## Run linting on parseltongue code (LIVE)
	@echo "=== Parseltongue Lint Demo (LIVE) ==="
	@echo ""
	$(RUFF) check src/parseltongue/ --statistics

demo-skills: ## List parseltongue skills
	@echo "=== Parseltongue Skills ==="
	@for skill in skills/*/SKILL.md; do \
		name=$$(sed -n '1,10s/^name:[[:space:]]*//p' "$$skill"); \
		echo "  - $$name"; \
	done

plugin-check: demo-tests demo-lint demo-skills ## Run all live demos
	@echo ""
	@echo "=== Parseltongue Plugin Check Complete ==="

# Include local overrides if they exist (before catch-all rule)
Makefile.local:;
-include Makefile.local

demo-check-async: ## Analyze the async code in this plugin (LIVE)
	@echo "=== Parseltongue check-async Demo (LIVE) ==="
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	printf '%s\n' 'import asyncio' 'import time' '' 'async def load(url):' \
		'    time.sleep(1)' '    return url' '' 'async def main():' \
		'    for url in ("a", "b"):' '        await load(url)' > "$$tmp/demo.py"; \
	cat "$$tmp/demo.py"; echo ""; \
	$(UV_RUN) python scripts/parseltongue_cli.py analyze-async "$$tmp/demo.py"

demo-parseltongue-commands: demo-check-async demo-tests ## Run every live command demo
	@echo ""
	@echo "=== Parseltongue command demos complete ==="

test-analyze-tests: ## Test analyze-tests command (runs test analysis tests)
	$(PYTEST) tests/ -v -k "analyze"

test-run-profiler: ## Test run-profiler command (runs performance tests)
	$(PYTEST) tests/ -v -k "perf or profil" --tb=short

test-check-async: ## Test check-async command (runs async pattern tests)
	$(PYTEST) tests/test_async_patterns.py tests/test_async_edge_cases.py -v
