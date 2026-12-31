# Leyline Plugin Makefile
# Infrastructure utilities: token tracking, quota management, plugin updates
#
# Uses shared Make includes from abstract plugin for DRY compliance

.PHONY: demo-leyline-commands ci clean debug-variables demo-formatting demo-quota demo-reinstall-all-plugins demo-skills \
	demo-tokens demo-update-all-plugins demo-verify-plugin deps help install-hooks mutation-test \
	plugin-check status test test-migrate-marketplace test-reinstall-all-plugins \
	test-update-all-plugins test-verify-plugin demo-migrate-marketplace

# Plugin-specific variables (must be before include)
SRC_DIRS := src tests scripts
COV_DIRS := src/leyline
MYPY_TARGETS := src/
BANDIT_TARGETS := src/
TEST_UNIT_ARGS := -v -m "not integration"

# Include shared configuration from abstract plugin
ABSTRACT_DIR := ../abstract
include $(ABSTRACT_DIR)/config/make/common.mk
include $(ABSTRACT_DIR)/config/make/python.mk

# Default target
help: ## Show this help message
	@echo "Leyline Plugin - Make Targets"
	@echo "=============================="
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# ---------- Dependencies ----------
deps: ## Install and sync dependencies
	$(UV) sync

# ---------- Testing ----------
test: ## Run all tests
	$(PYTEST) tests/ -v

# ---------- CI ----------
ci: lint type-check test ## Run CI pipeline
	@echo "CI pipeline completed!"

# ---------- Maintenance ----------
status: ## Show project overview
	@echo "Leyline Plugin Status:"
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
	$(MUTMUT) run --paths-to-mutate src/leyline --tests-dir tests/

# ---------- Demo/Dogfood Targets ----------
demo-tokens: ## Demo token estimation on leyline source
	@echo "=== Leyline Token Demo ==="
	@echo "Demonstrating token tracking capabilities..."
	@echo ""
	@echo "Step 1: Source code metrics"
	@echo "Python files: $$(find src/ -name '*.py' 2>/dev/null | wc -l)"
	@echo "Total lines: $$(find src/ -name '*.py' -exec cat {} \; 2>/dev/null | wc -l)"
	@echo ""
	@echo "Step 2: Token module check"
	@$(UV_RUN) python -c "from leyline.tokens import estimate_tokens; print(f'Token estimator available: {estimate_tokens([], \"sample prompt\")} tokens for a sample prompt')"
	@echo ""
	@echo "Token demo complete."

demo-quota: ## Check a quota and estimate a task's tokens, with a temporary store (LIVE)
	@echo "=== Leyline Quota Demo (LIVE) ==="
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	export CLAUDE_CONFIG_DIR="$$tmp"; \
	quota="$(UV_RUN) python -W ignore::RuntimeWarning -m leyline.quota_tracker demo"; \
	$$quota --check; \
	$$quota --estimate src/leyline/*.py

demo-skills: ## Validate leyline skill structure
	@echo "=== Leyline Skills Demo ==="
	@echo "Infrastructure skills:"
	@for skill in skills/*/SKILL.md; do \
		name=$$(sed -n '1,10s/^name:[[:space:]]*//p' "$$skill"); \
		echo "  - $$name"; \
	done
	@echo ""
	@echo "Commands:"
	@find commands/ -maxdepth 1 -name "*.md" 2>/dev/null | wc -l | xargs -I{} echo "  {} commands defined"

demo-formatting: ## Validate markdown-formatting skill structure
	@echo "=== Markdown Formatting Skill Demo ==="
	@echo "Checking skill structure..."
	@fail=0; \
	for f in SKILL.md modules/wrapping-rules.md; do \
		if [ -f "skills/markdown-formatting/$$f" ]; then echo "  $$f: OK"; \
		else echo "  $$f: MISSING"; fail=1; fi; \
	done; \
	echo ""; \
	echo "Frontmatter:"; \
	sed -n '1,10p' skills/markdown-formatting/SKILL.md \
		| { grep -E '^(name|category|estimated_tokens):' || true; } | sed 's/^/  /'; \
	echo ""; \
	echo "Checking prose compliance (lines > 80 chars outside frontmatter and code blocks):"; \
	n=$$(awk 'NR == 1 && /^---$$/ { fm = 1; next } \
		fm { if (/^---$$/) fm = 0; next } \
		/^```/ { code = !code; next } \
		!code && length($$0) > 80 && $$0 !~ /^\|/ { n++ } \
		END { print n + 0 }' skills/markdown-formatting/SKILL.md); \
	echo "  $$n violations found"; \
	[ "$$n" -eq 0 ] || fail=1; \
	exit $$fail
	@echo ""
	@echo "Formatting skill demo complete."

demo-reinstall-all-plugins: ## List what a reinstall would run, for a sample setup (LIVE)
	@echo "=== Leyline Reinstall All Plugins Demo (LIVE) ==="
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	mkdir "$$tmp/plugins"; \
	cp examples/demo/installed_plugins.json "$$tmp/plugins/"; \
	CLAUDE_CONFIG_DIR="$$tmp" python3 scripts/reinstall_all_plugins.py --list-only

demo-update-all-plugins: ## List the plugin versions in this checkout
	@echo "=== Leyline Plugin Versions ==="
	@echo ""
	@echo "Plugin versions:"
	@for dir in ../../plugins/*/; do \
		[ -f "$$dir/openpackage.yml" ] || continue; \
		name=$$(basename "$$dir"); \
		ver=$$(awk '/version/ { print $$2; exit }' "$$dir/openpackage.yml"); \
		echo "  $$name: $${ver:-?}"; \
	done
	@echo ""
	@echo "Use /leyline:update-all-plugins for full update workflow."

demo-verify-plugin: ## Check that leyline has the parts a plugin needs
	@echo "=== Leyline Structure Check ==="
	@echo ""
	@echo "Verifying leyline plugin structure..."
	@fail=0; \
	if [ -f openpackage.yml ]; then echo "  openpackage.yml: OK"; else echo "  openpackage.yml: MISSING"; fail=1; fi; \
	if [ -d skills ]; then echo "  skills/: OK ($$(find skills/ -name 'SKILL.md' | wc -l) skills)"; else echo "  skills/: MISSING"; fail=1; fi; \
	if [ -d src ]; then echo "  src/: OK ($$(find src/ -name '*.py' | wc -l) files)"; else echo "  src/: MISSING"; fail=1; fi; \
	if [ -d tests ]; then echo "  tests/: OK ($$(find tests/ -name 'test_*.py' | wc -l) tests)"; else echo "  tests/: MISSING"; fail=1; fi; \
	exit $$fail
	@echo ""
	@echo "Use /leyline:verify-plugin for full attestation verification."

test-reinstall-all-plugins: ## Test reinstall-all-plugins (runs plugin health tests)
	$(PYTEST) tests/test_plugin_health.py -v

test-update-all-plugins: ## Test update-all-plugins (runs update workflow tests)
	$(PYTEST) tests/test_update_all_plugins.py -v

test-verify-plugin: ## Test verify-plugin (runs plugin health tests)
	$(PYTEST) tests/test_plugin_health.py -v

plugin-check: demo-tokens demo-quota demo-skills demo-formatting demo-reinstall-all-plugins demo-update-all-plugins demo-verify-plugin status ## Run all demo workflows
	@echo ""
	@echo "=== Leyline Plugin Check Complete ==="

# Include local overrides if they exist (before catch-all rule)
Makefile.local:;
-include Makefile.local

test-migrate-marketplace: ## Test /migrate-marketplace (runs the tests of migrate_marketplace.py)
	$(UV_RUN) pytest tests/test_migrate_marketplace.py -v --no-cov

demo-migrate-marketplace: ## Preview the marketplace rename for a sample setup (LIVE)
	@echo "=== Leyline migrate-marketplace Demo (LIVE) ==="
	@# A stand-in answers "claude plugin list", so no real install is read.
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	mkdir -p "$$tmp/bin" "$$tmp/.claude/plugins"; \
	cp examples/demo/installed_plugins.json "$$tmp/.claude/plugins/"; \
	sed "s|@CHECKOUT@|$$(cd ../.. && pwd)|" examples/demo/known_marketplaces.json \
		> "$$tmp/.claude/plugins/known_marketplaces.json"; \
	cp examples/demo/claude-stand-in.sh "$$tmp/bin/claude"; chmod +x "$$tmp/bin/claude"; \
	env -u CLAUDE_CONFIG_DIR -u XDG_STATE_HOME HOME="$$tmp" PATH="$$tmp/bin:$$PATH" \
		python3 scripts/migrate_marketplace.py

demo-leyline-commands: demo-reinstall-all-plugins demo-migrate-marketplace ## Run every live command demo
