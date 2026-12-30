# Hookify Plugin Makefile
# Hook generation and pattern matching utilities
#
# Uses shared Make includes from abstract plugin

.PHONY: clean debug-variables demo-rules dev-setup help plugin-check status test test-from-hook \
	test-help test-hookify test-install demo-from-hook demo-hookify demo-help demo-install \
	demo-hookify-commands

# Plugin-specific variables (must be before include)
SRC_DIRS := core scripts tests
RUFF_TARGETS := core/ scripts/ tests/
MYPY_TARGETS := core/ scripts/
BANDIT_TARGETS := core/ scripts/
COV_DIRS := core
PYTEST_TARGETS := tests/

# Include shared configuration from abstract plugin
ABSTRACT_DIR := ../abstract
include $(ABSTRACT_DIR)/config/make/common.mk
include $(ABSTRACT_DIR)/config/make/python.mk

# ---------- Help ----------
help: ## Show this help message
	@echo "Hookify Plugin - Make Targets"
	@echo "============================="
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# ---------- Setup ----------
dev-setup: ## Install development dependencies
	@echo "Installing development dependencies..."
	$(UV) sync --all-extras
	$(UV_RUN) pre-commit install

# ---------- Maintenance ----------
status: ## Show project overview
	@echo "Hookify Plugin Status:"
	@echo "Skills:   $$(find skills/ -name 'SKILL.md' 2>/dev/null | wc -l)"
	@echo "Commands: $$(find commands/ -maxdepth 1 -name '*.md' 2>/dev/null | wc -l)"
	@echo "Agents:   $$(find agents/ -name '*.md' 2>/dev/null | wc -l)"
	@echo "Python:   $$(find . -name '*.py' -not -path '*/__pycache__/*' 2>/dev/null | wc -l) files"

# ---------- Demo/Dogfood Targets ----------
demo-rules: ## Demo rule engine functionality
	@echo "=== Hookify Rule Engine Demo ==="
	@echo "Core modules:"
	@for f in core/*.py; do \
		name=$$(basename "$$f" .py); \
		if [ "$$name" != "__init__" ]; then echo "  - $$name"; fi; \
	done

plugin-check: demo-rules status ## Run all demo workflows
	@echo ""
	@echo "=== Hookify Plugin Check Complete ==="

# ---------- Testing ----------
test: test-unit ## Run all tests

# Include local overrides if they exist
Makefile.local:;
-include Makefile.local

test-from-hook: ## Test /from-hook (runs the tests of hook_to_hookify.py)
	$(UV_RUN) pytest tests/test_hook_to_hookify.py -v --no-cov

test-help: ## Test /help (runs the tests of hookify_check.py)
	$(UV_RUN) pytest tests/test_hookify_check.py -v --no-cov

test-hookify: ## Test /hookify (runs the tests of hookify_check.py)
	$(UV_RUN) pytest tests/test_hookify_check.py -v --no-cov

test-install: ## Test /install (runs the tests of hookify_check.py, install_rule.py)
	$(UV_RUN) pytest tests/test_hookify_check.py tests/test_install_rule.py -v --no-cov

demo-from-hook: ## Convert a sample hook, then say why abstract's hooks stay hooks (LIVE)
	@echo "=== Hookify from-hook Demo (LIVE) ==="
	$(UV_RUN) python scripts/hook_to_hookify.py examples/pre_tool_dangerous_command.py
	@echo ""
	$(UV_RUN) python scripts/hook_to_hookify.py ../abstract/hooks --scan --output /dev/null || [ $$? -eq 1 ]

demo-hookify: ## Check a safe and a dangerous command against the rules (LIVE)
	@echo "=== Hookify hookify Demo (LIVE) ==="
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	for command in "git status" "git push --force origin main"; do \
		echo "$$ $$command"; \
		rc=0; $(UV_RUN) python scripts/hookify_check.py --project-dir "$$tmp" bash --command "$$command" || rc=$$?; \
		case "$$rc:$$command" in \
		  0:git\ status) echo "  allowed";; \
		  2:git\ push*) echo "  blocked";; \
		  *) echo "  [FAIL] unexpected exit $$rc"; exit 1;; \
		esac; \
	done

demo-help: demo-hookify ## Run the check /help explains (LIVE)

demo-install: ## Install the safe-defaults bundle in a temporary folder (LIVE)
	@echo "=== Hookify install Demo (LIVE) ==="
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	$(UV_RUN) python scripts/install_rule.py --bundle safe-defaults --target "$$tmp"; \
	echo ""; ls -1 "$$tmp"

demo-hookify-commands: demo-from-hook demo-help demo-hookify demo-install ## Run every live command demo
	@echo ""
	@echo "=== Hookify command demos complete ==="
