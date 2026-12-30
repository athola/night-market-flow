"""A command is covered by a target that runs its script.

The generator used to fill every gap with a recipe made of ``@echo``, and
the analyzer then counted that recipe as coverage. Applying it to this
repository would have added about 80 targets that run nothing, which is
the outcome /make-dogfood forbids.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

from dogfooder import MakefileAnalyzer, MakefileDogfooder, command_scripts

LIVE = "\t$(UV_RUN) python scripts/tool.py .\n"
TEXT = '\t@echo "Use /run-it for full workflow."\n'


def _plugin(tmp_path: Path, makefile: str, *, command: str | None = None) -> Path:
    """One plugin whose /run-it names scripts/tool.py."""
    plugin = tmp_path / "plugins" / "demo"
    for folder in ("commands", "scripts", "tests/unit"):
        (plugin / folder).mkdir(parents=True)
    (plugin / "README.md").write_text("Use `/run-it`.\n")
    (plugin / "commands" / "run-it.md").write_text(
        command or "python3 ${CLAUDE_PLUGIN_ROOT}/scripts/tool.py .\n"
    )
    (plugin / "scripts" / "tool.py").write_text("print('ok')\n")
    (plugin / "Makefile").write_text(makefile)
    return plugin


def _finding(tmp_path: Path) -> dict:
    return MakefileDogfooder(root_dir=tmp_path).analyze_plugin("demo")


class TestCommandScripts:
    """Which scripts a command document runs."""

    @pytest.mark.unit
    def test_reads_the_script_from_the_command_document(self, tmp_path: Path) -> None:
        plugin = _plugin(tmp_path, "")
        assert command_scripts(plugin, "run-it") == ["tool.py"]

    @pytest.mark.unit
    def test_follows_the_skill_the_command_hands_over_to(self, tmp_path: Path) -> None:
        plugin = _plugin(tmp_path, "", command="Run `Skill(demo:helper)`.\n")
        (plugin / "skills" / "helper").mkdir(parents=True)
        (plugin / "skills" / "helper" / "SKILL.md").write_text(
            "python3 plugins/demo/scripts/tool.py\n"
        )
        assert command_scripts(plugin, "run-it") == ["tool.py"]

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "Only prose here.\n",
            "python3 ${CLAUDE_PLUGIN_ROOT}/scripts/gone.py\n",
            "python3 plugins/other/scripts/tool.py\n",
            "python3 ${CLAUDE_PLUGIN_ROOT}/scripts/_vendored_helper.py\n",
            "python3 ${CLAUDE_PLUGIN_ROOT}/scripts/deferred_capture.py\n",
        ],
    )
    def test_ignores_what_is_not_the_commands_own_tool(
        self, tmp_path: Path, text: str
    ) -> None:
        """Missing files, other plugins and shared helpers do not count."""
        plugin = _plugin(tmp_path, "", command=text)
        (plugin / "scripts" / "_vendored_helper.py").write_text("")
        (plugin / "scripts" / "deferred_capture.py").write_text("")
        assert command_scripts(plugin, "run-it") == []


class TestRunsSomething:
    """Telling a recipe that runs a tool from one that prints text."""

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("makefile", "expected"),
        [
            ("demo-run-it: ## d\n" + LIVE, True),
            ("demo-run-it: ## d\n" + TEXT, False),
            ("demo-run-it: ## d\n" + TEXT + "\n# note\n" + LIVE, True),
            ("demo-run-it: ## d\n\t@echo a \\\n\t  tool.py\n", False),
            ("demo-run-it: ## d\n\t@echo a\n\t@exit 1\n", False),
            ("demo-run-it: real ## d\nreal:\n" + LIVE, True),
            ("demo-run-it: text ## d\ntext:\n" + TEXT, False),
            ("demo-run-it: demo-run-it ## d\n", False),
            ("ALL := real\ndemo-run-it: $(ALL) ## d\nreal:\n" + LIVE, True),
        ],
    )
    def test_reads_the_recipe_and_its_prerequisites(
        self, tmp_path: Path, makefile: str, expected: bool
    ) -> None:
        path = tmp_path / "Makefile"
        path.write_text(makefile)
        assert MakefileAnalyzer(path).runs_something("demo-run-it") is expected

    @pytest.mark.unit
    def test_a_variable_assignment_is_not_a_target(self, tmp_path: Path) -> None:
        path = tmp_path / "Makefile"
        path.write_text("UV_RUN := uv run\n")
        assert MakefileAnalyzer(path).targets == {}


class TestCoverage:
    """Which commands count as having a live demo."""

    @pytest.mark.unit
    def test_a_text_only_demo_is_a_gap(self, tmp_path: Path) -> None:
        _plugin(tmp_path, f"demo-run-it: ## d\n{TEXT}\ntest-run-it: ## t\n{LIVE}")
        finding = _finding(tmp_path)
        assert finding["missing_targets"] == ["demo-run-it"]
        assert finding["text_only_targets"] == ["demo-run-it"]
        assert finding["coverage_percent"] == 50

    @pytest.mark.unit
    def test_a_prompt_only_command_needs_no_target(self, tmp_path: Path) -> None:
        _plugin(tmp_path, "help:\n", command="Prose for the model.\n")
        finding = _finding(tmp_path)
        assert finding["missing_targets"] == []
        assert finding["prompt_only_commands"] == ["run-it"]

    @pytest.mark.unit
    def test_a_command_the_readme_omits_still_counts(self, tmp_path: Path) -> None:
        plugin = _plugin(tmp_path, "help:\n")
        (plugin / "README.md").write_text("# Demo\n")
        assert _finding(tmp_path)["missing_targets"] == ["demo-run-it", "test-run-it"]

    @pytest.mark.unit
    def test_an_exempt_demo_is_reported_with_its_reason(self, tmp_path: Path) -> None:
        _plugin(tmp_path, f"test-run-it: ## t\n{LIVE}")
        dogfooder = MakefileDogfooder(root_dir=tmp_path)
        dogfooder.no_live_demo = {"demo:run-it": "it calls the network"}
        finding = dogfooder.analyze_plugin("demo")
        assert finding["missing_targets"] == []
        assert finding["exempt_demos"] == {"demo-run-it": "it calls the network"}
        assert "it calls the network" in dogfooder.generate_report()

    @pytest.mark.unit
    def test_folders_without_a_plugin_are_not_counted(self, tmp_path: Path) -> None:
        _plugin(tmp_path, "help:\n")
        for name in ("__pycache__", ".cache", "shared"):
            (tmp_path / "plugins" / name).mkdir()
        assert (
            MakefileDogfooder(root_dir=tmp_path).analyze_all()["plugins_analyzed"] == 1
        )

    @pytest.mark.unit
    def test_findings_come_out_in_name_order(self, tmp_path: Path) -> None:
        for name in ("zeta", "alpha", "mid"):
            folder = tmp_path / "plugins" / name
            folder.mkdir(parents=True)
            (folder / "README.md").write_text("# x\n")
            (folder / "Makefile").write_text("help:\n")
        report = MakefileDogfooder(root_dir=tmp_path).analyze_all()
        assert [f["plugin"] for f in report["findings"]] == ["alpha", "mid", "zeta"]


class TestGeneration:
    """What the dogfooder writes, and what it leaves to a person."""

    def _generate(self, tmp_path: Path) -> str:
        dogfooder = MakefileDogfooder(root_dir=tmp_path)
        finding = dogfooder.analyze_plugin("demo")
        return dogfooder.generate_missing_targets("demo", finding)

    @pytest.mark.unit
    def test_writes_a_test_target_for_the_scripts_test_file(
        self, tmp_path: Path
    ) -> None:
        plugin = _plugin(tmp_path, "help:\n")
        (plugin / "tests" / "unit" / "test_tool.py").write_text("")
        (plugin / "tests" / "unit" / "test_tool_cli.py").write_text("")
        (plugin / "tests" / "unit" / "test_toolbox.py").write_text("")
        assert self._generate(tmp_path) == (
            "test-run-it: ## Test /run-it (runs the tests of tool.py)\n"
            "\t$(UV_RUN) pytest tests/unit/test_tool.py "
            "tests/unit/test_tool_cli.py -v\n"
        )

    @pytest.mark.unit
    def test_writes_nothing_it_cannot_make_live(self, tmp_path: Path) -> None:
        """No demo, and no test target when no test file exists."""
        _plugin(tmp_path, "help:\n")
        assert self._generate(tmp_path) == ""

    @pytest.mark.unit
    def test_replaces_a_text_only_test_target(self, tmp_path: Path) -> None:
        """A second rule of the same name would only override the first."""
        plugin = _plugin(tmp_path, f".PHONY: help\nhelp:\ntest-run-it: ## t\n{TEXT}")
        (plugin / "tests" / "unit" / "test_tool.py").write_text("")
        dogfooder = MakefileDogfooder(root_dir=tmp_path)
        finding = dogfooder.analyze_plugin("demo")
        generated = dogfooder.generate_missing_targets("demo", finding)
        dogfooder.apply_targets_to_makefile("demo", finding, generated)
        text = (plugin / "Makefile").read_text()
        assert text.count("\ntest-run-it:") == 1
        assert "pytest tests/unit/test_tool.py" in text
        assert "full workflow" not in text

    @pytest.mark.unit
    def test_phony_gains_only_what_was_written(self, tmp_path: Path) -> None:
        plugin = _plugin(tmp_path, ".PHONY: help\nhelp:\n")
        (plugin / "tests" / "unit" / "test_tool.py").write_text("")
        dogfooder = MakefileDogfooder(root_dir=tmp_path)
        finding = dogfooder.analyze_plugin("demo")
        generated = dogfooder.generate_missing_targets("demo", finding)
        dogfooder.apply_targets_to_makefile("demo", finding, generated)
        dogfooder.fix_makefile_pronounce("demo", finding)
        phony = (plugin / "Makefile").read_text().splitlines()[0]
        assert phony == ".PHONY: help test-run-it"

    @pytest.mark.unit
    def test_the_report_names_the_demo_to_write_and_its_script(
        self, tmp_path: Path
    ) -> None:
        _plugin(tmp_path, "help:\n")
        dogfooder = MakefileDogfooder(root_dir=tmp_path)
        dogfooder.analyze_plugin("demo")
        assert "demo-run-it (runs tool.py)" in dogfooder.generate_report()


class TestLiveLabel:
    """A target labeled LIVE has to run a tool."""

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("recipe", "honest"),
        [
            ("\t@find skills/ -name SKILL.md | wc -l\n", False),
            ("\t@head -40 skills/onboard/SKILL.md\n", False),
            ("\t@echo python3 scripts/tool.py\n", False),
            ("\t@git log --oneline -5\n", True),
            ("\t$(RUFF) check src\n", True),
            ("\t@./target/release/app detect\n", True),
            ("\t@set -e; for x in a b; do ./scripts/tool.sh $$x; done\n", True),
        ],
    )
    def test_live_means_a_tool_ran(
        self, tmp_path: Path, recipe: str, honest: bool
    ) -> None:
        """Listing files is no demonstration, whatever the help text says."""
        _plugin(tmp_path, f"demo-it: ## Demo (LIVE)\n{recipe}")
        expected = [] if honest else ["demo-it"]
        assert _finding(tmp_path)["false_live_targets"] == expected

    @pytest.mark.unit
    def test_a_prerequisite_may_run_the_tool(self, tmp_path: Path) -> None:
        _plugin(tmp_path, f"demo-it: real ## Demo (LIVE)\nreal:\n{LIVE}")
        assert _finding(tmp_path)["false_live_targets"] == []

    @pytest.mark.unit
    def test_the_report_names_a_false_label(self, tmp_path: Path) -> None:
        _plugin(tmp_path, "demo-it: ## Demo (LIVE)\n\t@ls\n")
        dogfooder = MakefileDogfooder(root_dir=tmp_path)
        dogfooder.analyze_plugin("demo")
        assert "Say LIVE but run no tool: demo-it" in dogfooder.generate_report()


class TestRepositoryDetails:
    """Makefile shapes found in this repository."""

    @pytest.mark.unit
    def test_a_measurement_in_an_echo_is_not_fixed_text(self, tmp_path: Path) -> None:
        _plugin(tmp_path, 'demo-it: ## d\n\t@echo "Skills: $$(ls | wc -l)"\n')
        assert _finding(tmp_path)["text_only_targets"] == []

    @pytest.mark.unit
    def test_a_generated_target_skips_a_configured_coverage_gate(
        self, tmp_path: Path
    ) -> None:
        """One test file cannot meet the threshold of the whole suite."""
        plugin = _plugin(tmp_path, "help:\n")
        (plugin / "tests" / "unit" / "test_tool.py").write_text("")
        (plugin / "pyproject.toml").write_text('addopts = ["--cov=src"]\n')
        dogfooder = MakefileDogfooder(root_dir=tmp_path)
        finding = dogfooder.analyze_plugin("demo")
        generated = dogfooder.generate_missing_targets("demo", finding)
        assert generated.endswith("test_tool.py -v --no-cov\n")
        dogfooder.apply_targets_to_makefile("demo", finding, generated)
        assert not (plugin / "Makefile").read_text().endswith("\n\n")

    @pytest.mark.unit
    def test_a_static_pattern_rule_is_reported_under_each_name(
        self, tmp_path: Path
    ) -> None:
        """``$(DEMOS): demo-%:`` hid six echo-only demos in spec-kit."""
        _plugin(tmp_path, f"DEMOS := demo-a demo-b\n$(DEMOS): demo-%:\n{TEXT}")
        assert _finding(tmp_path)["text_only_targets"] == ["demo-a", "demo-b"]
