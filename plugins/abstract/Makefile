# Abstract Plugin Makefile
# Supports cross-platform builds with proper error handling and automatic variables
#
# Modular Structure Available:
#   This Makefile is self-contained, but reusable components are in config/make/:
#   - config/make/common.mk  : Variables, tool detection, helper macros
#   - config/make/python.mk  : Python quality targets (format, lint, test)
#
#   To use modular includes in your own projects:
#     include config/make/common.mk
#     include config/make/python.mk

.PHONY: analyze-skill audit-all audit-skill check check-compliance ci-check clean debug-variables \
	demo-abstract-commands demo-analyzer demo-skills demo-tokens demo-validate-plugin demo-validation \
	demo-verify dev-setup estimate-tokens eval-report help improve-skill install-hooks mutation-test \
	plugin-check status test test-aggregate-logs test-analyze-skill test-context-report \
	test-create-command test-create-hook test-create-skill test-hooks-eval test-make-dogfood \
	test-plugin-review test-promote-discussions test-rules-eval test-self-improve test-validate-hook \
	test-validate-plugin validate-plugin validate-self validate-skill-descriptions verify-install \
	demo-aggregate-logs demo-analyze-skill demo-context-report demo-create-command demo-create-hook \
	demo-create-skill demo-hooks-eval demo-make-dogfood demo-plugin-review demo-rules-eval \
	demo-self-improve demo-validate-hook

# Plugin-specific variables (must be before include)
ABSTRACT_DIR := .
SCRIPTS_DIR ?= scripts
SRC_DIR ?= src/abstract
SKILLS_DIR ?= skills
SRC_DIRS := $(SCRIPTS_DIR) $(SRC_DIR)
COV_DIRS := $(SRC_DIRS)
RUFF_TARGETS := $(SRC_DIRS)
MYPY_TARGETS := $(SRC_DIRS)
BANDIT_TARGETS := $(SRC_DIRS)
TEST_QUICK_ARGS := -v --no-cov --tb=short

# Include shared configuration from abstract plugin (self)
include $(ABSTRACT_DIR)/config/make/common.mk
include $(ABSTRACT_DIR)/config/make/python.mk

# Optional tool detection, used only by install-hooks
HAS_PRE_COMMIT := $(shell command -v pre-commit 2>/dev/null)

# Prevent parallel execution for targets that share resources

# Default target - auto-generated from ## comments
help: ## Show this help message
	@echo ""
	@echo "Abstract Plugin - Make Targets"
	@echo "=============================="
	@echo ""
	@awk 'BEGIN {FS = ":.*?## "; section=""} \
		/^# [A-Z][A-Z ]+$$/ { \
			if (section != "") print ""; \
			gsub(/^# /, "", $$0); \
			section = $$0; \
			printf "\033[1m%s:\033[0m\n", section; \
		} \
		/^[a-zA-Z_-]+:.*?## / { \
			printf "  %-20s %s\n", $$1, $$2; \
		}' $(MAKEFILE_LIST)
	@echo ""
	@echo "Skill tools require TARGET=<path> argument (e.g., make analyze-skill TARGET=skills/foo)"

# DEVELOPMENT
check: ## Run all validation checks
	@echo "Running dependency validation..."
	$(UV_RUN_PYTHON) $(SCRIPTS_DIR)/abstract_validator.py --scan

test: format-check lint type-check security test-unit ## Run all quality checks
	@echo "All quality checks passed!"

# SETUP
install-hooks: ## Install pre-commit hooks
ifndef HAS_PRE_COMMIT
	@echo "[WARNING] pre-commit not found. Installing via uv..."
	@$(UV) pip install pre-commit
endif
	@echo "Installing pre-commit hooks..."
	$(UV_RUN) pre-commit install

status: ## Show project overview
	@echo "Abstract Plugin Status:"
	@echo "Skills: $$(find $(SKILLS_DIR)/ -name 'SKILL.md' 2>/dev/null | wc -l)"
	@echo "Scripts: $$(find $(SRC_DIRS) -name '*.py' 2>/dev/null | wc -l)"
	@echo "Tests: $$(find tests/ -name 'test_*.py' 2>/dev/null | wc -l)"

# SKILL ANALYSIS
analyze-skill: ## Analyze skill complexity (TARGET=<path>)
	$(call require_path,$@)
	$(UV_RUN_PYTHON) $(SCRIPTS_DIR)/skill_analyzer.py $(if $(filter %.md,$(TARGET)),--file,--directory) "$(TARGET)"

validate-skill-descriptions: ## Validate skill descriptions follow best practices
	@echo "Validating skill descriptions..."
	@PYTHONPATH=src $(PYTEST) tests/test_skill_structure.py -v --tb=short || { echo "Some skills need description improvements"; exit 1; }

validate-plugin: ## Validate plugin structure (TARGET=<path>, defaults to current dir)
	@echo "Validating plugin structure..."
	$(UV_RUN_PYTHON) $(SCRIPTS_DIR)/validate_plugin.py "$(or $(TARGET),.)"

validate-self: ## Validate this plugin's structure
	@echo "Validating abstract plugin structure..."
	$(UV_RUN_PYTHON) $(SCRIPTS_DIR)/validate_plugin.py .

estimate-tokens: ## Estimate token usage (TARGET=<path>)
	$(call require_path,$@)
	$(UV_RUN_PYTHON) $(SCRIPTS_DIR)/token_estimator.py --file "$(TARGET)"

audit-skill: ## detailed skill audit (TARGET=<path>)
	$(call require_path,$@)
	@echo "Note: This command references moved tools. Using skills-eval module instead."
	$(UV_RUN_PYTHON) -c "from abstract.skills_eval import SkillsAuditor; from pathlib import Path; auditor = SkillsAuditor(Path('$(TARGET)').parent if '$(TARGET)'.endswith('SKILL.md') else Path('$(TARGET)')); result = auditor.audit_skills(); print(f'Score: {result.get(\"average_score\", 0):.1f}/100')"

improve-skill: ## Generate improvement plan (TARGET=<path>)
	$(call require_path,$@)
	@echo "Note: This command references moved tools. Using skills-eval module instead."
	$(UV_RUN_PYTHON) -c "from abstract.skills_eval import ImprovementSuggester; from pathlib import Path; target = Path('$(TARGET)'); skill = target.parent if target.name == 'SKILL.md' else target; result = ImprovementSuggester(skill.parent).analyze_skill(skill.name); issues, suggestions = result.get('issues', []), result.get('suggestions', []); print('\\n'.join([f'Issues: {len(issues)}'] + [f'  - {x}' for x in issues] + [f'Suggestions: {len(suggestions)}'] + [f'  - {x}' for x in suggestions]))"

check-compliance: ## Check standards compliance (TARGET=<path>)
	$(call require_path,$@)
	@echo "Note: This command references moved tools. Using skills-eval module instead."
	$(UV_RUN_PYTHON) -c "from abstract.skills_eval import ComplianceChecker; from pathlib import Path; checker = ComplianceChecker(Path('$(TARGET)').parent if '$(TARGET)'.endswith('SKILL.md') else Path('$(TARGET)')); result = checker.check_compliance(); print(f'Compliant: {result.get(\"compliant\", False)}'); print(f'Total Skills: {result.get(\"total_skills\", 0)}')"

# EVALUATION
audit-all: ## Audit all skills in ~/.claude/
	@echo "Auditing all skills in ~/.claude/..."
	@echo "Note: This command references moved tools. Using skills-eval module instead."
	$(UV_RUN_PYTHON) -c "from abstract.skills_eval import SkillsAuditor; from pathlib import Path; auditor = SkillsAuditor(Path('~/.claude').expanduser()); result = auditor.audit_skills(); print(f'Total: {result.get(\"total_skills\", 0)}'); print(f'Average Score: {result.get(\"average_score\", 0):.1f}/100'); print(f'Well-structured: {result.get(\"well_structured\", 0)}')"

eval-report: ## Generate detailed evaluation report
	@echo "Generating detailed evaluation report..."
	$(UV_RUN_PYTHON) -c "from abstract.skills_eval import SkillsAuditor; from pathlib import Path; auditor = SkillsAuditor(Path('.')); result = auditor.audit_skills(); lines = ['# Skills Evaluation Report', f'Total Skills: {result.get(\"total_skills\", 0)}', f'Average Score: {result.get(\"average_score\", 0):.1f}/100']; Path('evaluation-report.md').write_text('\n'.join(lines)); print('Report saved to evaluation-report.md')"

# UTILITIES
dev-setup: ## Complete development environment setup
	@echo "Setting up development environment..."
	@$(UV) sync --dev
	@$(MAKE) install-hooks
	@echo "[OK] Development environment ready!"
	@echo ""
	@echo "Next steps:"
	@echo "  1. Run 'make test' to verify setup"
	@echo "  2. Create a feature branch for your changes"
	@echo "  3. Make your changes and commit with conventional format"

ci-check: test ## Run all CI checks locally (same gates as test)
	@echo "[OK] All CI checks passed!"

verify-install: ## Verify installation works correctly
	@echo "Verifying installation..."
	@$(UV_RUN_PYTHON) -c "import abstract; print('[OK] Abstract module imports successfully')"
	@$(UV_RUN_PYTHON) -c "from abstract.cli_framework import AbstractCLI; print('[OK] CLI framework imports successfully')"
	@$(UV_RUN_PYTHON) $(SCRIPTS_DIR)/token_estimator.py --version && echo "[OK] CLI tools work correctly"
	@echo "[OK] Installation verification complete"

mutation-test: ## Run mutation testing
	$(MUTMUT) run --paths-to-mutate src/abstract --tests-dir tests/

# ---------- Demo/Dogfood Targets (LIVE) ----------
demo-validation: ## Demonstrate plugin validation (LIVE)
	@echo "=== Abstract Validation Demo (LIVE) ==="
	@echo ""
	$(UV_RUN_PYTHON) $(SCRIPTS_DIR)/validate_plugin.py .

demo-tokens: ## Demonstrate token estimation (LIVE)
	@echo "=== Abstract Token Estimation Demo (LIVE) ==="
	@echo ""
	$(UV_RUN_PYTHON) $(SCRIPTS_DIR)/token_estimator.py --file $(SKILLS_DIR)/skill-authoring/SKILL.md

demo-analyzer: ## Demonstrate skill analyzer (LIVE)
	@echo "=== Abstract Skill Analyzer Demo (LIVE) ==="
	@echo ""
	$(UV_RUN_PYTHON) $(SCRIPTS_DIR)/skill_analyzer.py --directory $(SKILLS_DIR)/skill-authoring

demo-skills: ## List available skills
	@echo "=== Abstract Skills ==="
	@for skill in $(SKILLS_DIR)/*/SKILL.md; do \
		name=$$(sed -n '1,10s/^name:[[:space:]]*//p' "$$skill"); \
		echo "  - $$name"; \
	done

demo-verify: ## Demonstrate the finding-verifier promotion gate (LIVE)
	@echo "=== Finding-Verifier Promotion Gate Demo (LIVE) ==="
	@echo ""
	@echo "Finding at a live location (gate should NOT skip):"
	@out=$$($(UV_RUN_PYTHON) $(SCRIPTS_DIR)/finding_verifier.py \
		--where "plugins/abstract/scripts/finding_verifier.py:50-60"); \
		printf '%s\n' "$$out"; \
		case "$$out" in *"skip_promotion: False"*) ;; *) echo "[FAIL] the live location was skipped"; exit 1 ;; esac
	@echo ""
	@echo "Finding whose location was refactored away (gate SHOULD skip):"
	@out=$$($(UV_RUN_PYTHON) $(SCRIPTS_DIR)/finding_verifier.py \
		--where "plugins/abstract/scripts/removed_long_ago.py"); \
		printf '%s\n' "$$out"; \
		case "$$out" in *"skip_promotion: True"*) ;; *) echo "[FAIL] the removed location was not skipped"; exit 1 ;; esac

plugin-check: demo-validation demo-tokens demo-analyzer demo-verify ## Run all live demos
	@echo ""
	@echo "=== Abstract Plugin Check Complete ==="

# Include local overrides if they exist (before catch-all rule)
Makefile.local:;
-include Makefile.local

demo-validate-plugin: ## Demo validate-plugin command (LIVE)
	@echo "=== validate-plugin Demo (LIVE) ==="
	@echo ""
	@echo "Running validate-plugin on abstract plugin..."
	@echo ""
	$(UV_RUN) python scripts/validate_plugin.py .
	@echo ""
	@echo "Use /validate-plugin for full workflow."

test-validate-plugin: ## Test validate-plugin command (runs plugin structure tests)
	$(PYTEST) tests/ -v -k "plugin" --tb=short
	$(UV_RUN_PYTHON) $(SCRIPTS_DIR)/validate_plugin.py .
	@echo "[OK] validate-plugin works"

test-aggregate-logs: ## Test /aggregate-logs (runs the tests of aggregate_skill_logs.py)
	$(UV_RUN) pytest tests/scripts/test_aggregate_skill_logs.py -v --no-cov

test-analyze-skill: ## Test /analyze-skill (runs the tests of skill_analyzer.py)
	$(UV_RUN) pytest tests/scripts/test_skill_analyzer.py -v --no-cov

test-context-report: ## Test /context-report (runs the tests of context_optimizer.py, token_estimator.py)
	$(UV_RUN) pytest tests/scripts/test_context_optimizer.py tests/scripts/test_token_estimator.py tests/scripts/test_token_estimator_cli.py -v --no-cov

test-create-command: ## Test /create-command (runs the tests of validate_plugin.py)
	$(UV_RUN) pytest tests/unit/scripts/test_validate_plugin.py tests/unit/test_validate_plugin.py tests/unit/test_validate_plugin_agents.py -v --no-cov

test-create-hook: ## Test /create-hook (runs the tests of hook_validator.py, validate_plugin.py)
	$(UV_RUN) pytest tests/scripts/test_hook_validator.py tests/unit/scripts/test_validate_plugin.py tests/unit/test_validate_plugin.py tests/unit/test_validate_plugin_agents.py -v --no-cov

test-create-skill: ## Test /create-skill (runs the tests of skill_analyzer.py, skill_validator.py)
	$(UV_RUN) pytest tests/scripts/test_skill_analyzer.py tests/scripts/test_skill_validator.py -v --no-cov

test-hooks-eval: ## Test /hooks-eval (runs the tests of hook_validator.py, validate_plugin.py)
	$(UV_RUN) pytest tests/scripts/test_hook_validator.py tests/unit/scripts/test_validate_plugin.py tests/unit/test_validate_plugin.py tests/unit/test_validate_plugin_agents.py -v --no-cov

test-make-dogfood: ## Test /make-dogfood (runs the tests of makefile_dogfooder.py)
	$(UV_RUN) pytest tests/scripts/test_makefile_dogfooder_cli.py tests/test_makefile_dogfooder.py -v --no-cov

test-plugin-review: ## Test /plugin-review (runs the tests of hook_validator.py)
	$(UV_RUN) pytest tests/scripts/test_hook_validator.py -v --no-cov

test-promote-discussions: ## Test /promote-discussions (runs the tests of promote_discussion_to_issue.py)
	$(UV_RUN) pytest tests/scripts/test_promote_discussion_to_issue.py -v --no-cov

test-rules-eval: ## Test /rules-eval (runs the tests of rules_validator.py)
	$(UV_RUN) pytest tests/scripts/test_rules_validator.py -v --no-cov

test-self-improve: ## Test /self-improve (runs the tests of self_improve.py)
	$(UV_RUN) pytest tests/scripts/test_self_improve.py tests/test_self_improve_skill.py tests/test_self_improve_workflow.py -v --no-cov

test-validate-hook: ## Test /validate-hook (runs the tests of hook_validator.py)
	$(UV_RUN) pytest tests/scripts/test_hook_validator.py -v --no-cov

demo-abstract-commands: demo-aggregate-logs demo-analyze-skill demo-context-report demo-create-command demo-create-hook demo-create-skill demo-hooks-eval demo-make-dogfood demo-plugin-review demo-rules-eval demo-self-improve demo-validate-hook demo-validate-plugin ## Run every live command demo
	@echo ""
	@echo "=== Abstract command demos complete ==="

demo-aggregate-logs: ## Turn the sample skill logs into a LEARNINGS.md (LIVE)
	@echo "=== aggregate-logs Demo (LIVE) ==="
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	cp -R examples/demo/skills "$$tmp/skills"; \
	CLAUDE_CONFIG_DIR="$$tmp" $(UV_RUN_PYTHON) $(SCRIPTS_DIR)/aggregate_skill_logs.py 36500; \
	echo ""; \
	sed -n '1,40p' "$$tmp/skills/LEARNINGS.md"

demo-analyze-skill: ## Measure one skill's size and suggest how to split it (LIVE)
	@echo "=== analyze-skill Demo (LIVE) ==="
	$(UV_RUN_PYTHON) $(SCRIPTS_DIR)/skill_analyzer.py --file $(SKILLS_DIR)/modular-skills/SKILL.md

demo-context-report: ## Report the context cost of one skill folder (LIVE)
	@echo "=== context-report Demo (LIVE) ==="
	$(UV_RUN_PYTHON) $(SCRIPTS_DIR)/context_optimizer.py report $(SKILLS_DIR)/skill-authoring

demo-create-command: demo-validate-plugin ## Run the check /create-command ends with (LIVE)

demo-create-hook: demo-validate-hook demo-validate-plugin ## Run the checks /create-hook ends with (LIVE)

demo-create-skill: demo-analyze-skill ## Run the checks /create-skill ends with (LIVE)
	@echo "=== create-skill Demo (LIVE) ==="
	@# Exit 1 means the skill passes with warnings. Exit 2 means errors.
	@rc=0; $(UV_RUN_PYTHON) $(SCRIPTS_DIR)/skill_validator.py --path $(SKILLS_DIR)/skill-authoring/SKILL.md || rc=$$?; \
	[ "$$rc" -le 1 ] || exit "$$rc"

demo-hooks-eval: demo-validate-hook demo-validate-plugin ## Run the checks /hooks-eval starts from (LIVE)

demo-make-dogfood: ## Find commands of this repository without a live demo (LIVE)
	@echo "=== make-dogfood Demo (LIVE) ==="
	$(UV_RUN_PYTHON) $(SCRIPTS_DIR)/makefile_dogfooder.py --root ../.. --mode analyze

demo-plugin-review: demo-validate-hook ## Run the hook check /plugin-review includes (LIVE)

demo-rules-eval: ## Score this repository's own rules (LIVE)
	@echo "=== rules-eval Demo (LIVE) ==="
	$(UV_RUN_PYTHON) $(SCRIPTS_DIR)/rules_validator.py ../../.claude/rules

demo-self-improve: ## Mine a sample session for friction (LIVE)
	@echo "=== self-improve Demo (LIVE) ==="
	$(UV_RUN_PYTHON) $(SCRIPTS_DIR)/self_improve.py mine --transcript examples/demo/session.jsonl

demo-validate-hook: ## Validate this plugin's hook manifest and one hook (LIVE)
	@echo "=== validate-hook Demo (LIVE) ==="
	$(UV_RUN_PYTHON) $(SCRIPTS_DIR)/hook_validator.py hooks/hooks.json -v
	$(UV_RUN_PYTHON) $(SCRIPTS_DIR)/hook_validator.py hooks/agent_dispatch_guard.py -v
