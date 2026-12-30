# Attune Plugin Makefile
# Project initialization and workflow automation
#
# Uses shared Make includes from abstract plugin for DRY compliance

.PHONY: clean debug-variables demo-attune-commands demo-brainstorm demo-skills demo-validate \
	dev-setup help plugin-check status test test-integration test-project-init test-upgrade-project \
	test-validate test-verbose demo-arch-init demo-project-init demo-upgrade-project test-arch-init

# Plugin-specific variables (must be before include)
SRC_DIRS := scripts tests
RUFF_TARGETS := scripts/ tests/
MYPY_TARGETS := scripts/
BANDIT_TARGETS := scripts/
COV_DIRS := scripts
PYTEST_TARGETS := tests/

# Include shared configuration from abstract plugin
ABSTRACT_DIR := ../abstract
include $(ABSTRACT_DIR)/config/make/common.mk
include $(ABSTRACT_DIR)/config/make/python.mk

# ---------- Help ----------
help: ## Show this help message
	@echo "Attune Plugin - Make Targets"
	@echo "============================="
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# ---------- Setup ----------
dev-setup: ## Install development dependencies
	@echo "Installing development dependencies..."
	$(UV) sync --all-extras
	$(UV_RUN) pre-commit install

# ---------- Testing ----------
# test-unit and test-coverage come from python.mk; test is defined below.
test-integration: ## Run integration tests only
	@echo "Running integration tests..."
	$(PYTEST) $(PYTEST_TARGETS) -v -m integration

test-verbose: ## Run tests with verbose output
	@echo "Running tests with verbose output..."
	$(PYTEST) $(PYTEST_TARGETS) -vv --tb=short

# ---------- Maintenance ----------
status: ## Show project overview
	@echo "Attune Plugin Status:"
	@echo "Skills:   $$(find skills/ -name 'SKILL.md' 2>/dev/null | wc -l)"
	@echo "Commands: $$(find commands/ -maxdepth 1 -name '*.md' 2>/dev/null | wc -l)"
	@echo "Agents:   $$(find agents/ -name '*.md' 2>/dev/null | wc -l)"
	@echo "Tests:    $$(find tests/ -name 'test_*.py' 2>/dev/null | wc -l)"

# ---------- Demo/Dogfood Targets ----------
demo-validate: ## Run /attune:validate's checker on this repository (LIVE)
	@echo "=== Attune Validate Demo (LIVE) ==="
	@echo "Validating the repository root this plugin ships in..."
	@rc=0; $(UV_RUN) python scripts/validate_project.py --path ../.. || rc=$$?; \
	case $$rc in \
	  0) echo "Verdict: every check passed";; \
	  3) echo "Verdict: warnings only (see recommendations above)";; \
	  2) echo "Verdict: a critical check failed"; exit 2;; \
	  *) echo "Validator failed with exit $$rc"; exit $$rc;; \
	esac

test-validate: ## Test /attune:validate (runs the project validator tests)
	$(PYTEST) tests/test_validate_project.py -v

demo-brainstorm: ## Demo brainstorming workflow
	@echo "=== Attune Brainstorm Demo ==="
	@echo "Demonstrating project-brainstorming skill..."
	@echo ""
	@echo "Step 1: Brainstorming phases"
	@echo "  1. Problem definition"
	@echo "  2. Solution exploration"
	@echo "  3. Architecture decisions"
	@echo "  4. Implementation planning"
	@echo ""
	@echo "Step 2: Available agents"
	@for agent in agents/*.md; do \
		name=$$(basename "$$agent" .md); \
		echo "  - $$name"; \
	done
	@echo ""
	@echo "Step 3: Integration with other skills"
	@echo "  -> project-specification (output)"
	@echo "  -> project-planning (next step)"
	@echo "  -> project-execution (final step)"
	@echo ""
	@echo "Brainstorm demo complete. Use /attune:brainstorm to start ideation."

demo-skills: ## Validate attune skill structure
	@echo "=== Attune Skills Demo ==="
	@echo "Project workflow skills:"
	@for skill in skills/*/SKILL.md; do \
		name=$$(sed -n '1,10s/^name:[[:space:]]*//p' "$$skill"); \
		echo "  - $$name"; \
	done
	@echo ""
	@echo "Skill coverage:"
	@fail=0; for skill in project-init-playbook project-brainstorming project-specification project-planning project-execution architecture-aware-init makefile-generation precommit-setup workflow-setup; do \
		if [ -f "skills/$$skill/SKILL.md" ]; then \
			printf '  %-24s [OK]\n' "$$skill:"; \
		else \
			printf '  %-24s [X]\n' "$$skill:"; fail=1; \
		fi; \
	done; exit $$fail

test: lint type-check ## Run all tests
	$(PYTEST) $(PYTEST_TARGETS)

plugin-check: demo-project-init demo-brainstorm demo-skills ## Run all demo workflows
	@echo ""
	@echo "=== Attune Plugin Check Complete ==="

# Include local overrides if they exist (before catch-all rule)
Makefile.local:;
-include Makefile.local

test-project-init: ## Test /project-init (runs the tests of attune_init.py, attune_upgrade.py)
	$(UV_RUN) pytest tests/test_attune_init_git_templates.py tests/test_attune_init_structure.py tests/test_attune_upgrade.py -v --no-cov

test-upgrade-project: ## Test /upgrade-project (runs the tests of project_detector.py)
	$(UV_RUN) pytest tests/test_project_detector.py -v --no-cov

demo-arch-init: ## Scaffold a hexagonal project in a temporary folder (LIVE)
	@echo "=== Attune arch-init Demo (LIVE) ==="
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	$(UV_RUN) python scripts/attune_arch_init.py --path "$$tmp" --name demo-app \
		--project-type web-api --domain-complexity moderate --team-size 5-15 \
		--language python --arch hexagonal --no-research --accept-recommendation; \
	echo ""; echo "Written:"; \
	(cd "$$tmp" && find . -path ./.git -prune -o -type f -print | sort)

demo-project-init: ## Scaffold a Python project in a temporary folder (LIVE)
	@echo "=== Attune project-init Demo (LIVE) ==="
	@set -e; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	$(UV_RUN) python scripts/attune_init.py --path "$$tmp" --name demo-app \
		--lang python --author "Demo Author" --email demo@example.com; \
	echo ""; echo "Written:"; \
	(cd "$$tmp" && find . -path ./.git -prune -o -type f -print | sort)

demo-upgrade-project: ## Detect what this plugin's own setup is missing (LIVE)
	@echo "=== Attune upgrade-project Demo (LIVE) ==="
	$(UV_RUN) python scripts/project_detector.py .

demo-attune-commands: demo-arch-init demo-project-init demo-upgrade-project demo-validate ## Run every live command demo
	@echo ""
	@echo "=== Attune command demos complete ==="

test-arch-init: ## Test /arch-init (runs the tests of attune_arch_init.py)
	$(UV_RUN) pytest tests/unit/test_arch_init_main.py tests/unit/test_present_recommendation.py tests/unit/test_research_file.py -v --no-cov
