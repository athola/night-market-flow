# Herald Plugin Makefile
# Standalone notification system

.PHONY: help deps fix check clean \
	status debug-variables \
	test test-notify test-release-countdown \
	demo-notify demo-release-countdown demo-herald-commands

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
	@echo "Herald Plugin - Make Targets"
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

deps: ## Install dependencies
	$(UV) sync

fix: ## Auto-fix lint issues
	$(RUFF) check --fix $(RUFF_TARGETS)

test: ## Run tests
	$(PYTEST) $(PYTEST_TARGETS) -v --tb=short

test-notify: ## Test /notify (runs the tests of notify.py)
	$(PYTEST) tests/test_notify.py tests/test_notify_cli.py -v --no-cov

test-release-countdown: ## Test /release-countdown (runs the tests of release_countdown.py)
	$(PYTEST) tests/test_release_countdown.py -v --no-cov

demo-notify: ## Show the alert a failed build would send, and send nothing (LIVE)
	@echo "=== Herald notify Demo (LIVE) ==="
	$(UV_RUN) python scripts/notify.py pipeline_failure --source demo \
		--detail "Build failed on main" --dry-run

demo-release-countdown: ## Show a release stopped because nobody could be told (LIVE)
	@echo "=== Herald release-countdown Demo (LIVE) ==="
	RELEASE_WEBHOOK_URL= $(UV_RUN) python scripts/release_countdown.py \
		--minutes 1 --release v0.0.0-demo --repo owner/name || [ $$? -eq 2 ]

demo-herald-commands: demo-notify demo-release-countdown ## Run every live command demo

check: lint type-check test ## Run all checks
	@echo "All checks passed!"

status: ## Show project overview
	@echo "Herald Plugin Status:"
	@echo "Scripts:  $$(find scripts/ -name '*.py' 2>/dev/null | wc -l)"
	@echo "Tests:    $$(find tests/ -name 'test_*.py' 2>/dev/null | wc -l)"

Makefile.local:;
-include Makefile.local
