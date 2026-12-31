"""Initializing or upgrading must not destroy or half-write the user's work."""

from __future__ import annotations

import io
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import attune_arch_init
import attune_init
import attune_upgrade
import plugin_project_init
import validate_project
from architecture_researcher import PARADIGMS, ArchitectureResearcher, ProjectContext
from template_customizer import TemplateCustomizer
from template_engine import get_default_variables, validate_project_name

PLUGIN_ROOT = Path(__file__).resolve().parents[1]


def _run(monkeypatch: pytest.MonkeyPatch, module, *argv: str) -> None:
    monkeypatch.setattr(sys, "argv", [module.__name__, *argv])
    module.main()


@pytest.fixture(autouse=True)
def _no_custom_templates(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("ATTUNE_TEMPLATES_PATH", raising=False)


def _writers() -> tuple[TemplateCustomizer, ArchitectureResearcher]:
    context = ProjectContext(
        project_type="web-api",
        domain_complexity="moderate",
        team_size="5-15",
        language="python",
    )
    return (
        TemplateCustomizer("layered", "app", "python"),
        ArchitectureResearcher(context),
    )


def test_arch_docs_do_not_overwrite_earlier_documents(tmp_path: Path) -> None:
    """A second run keeps the user's documents and numbers a new ADR."""
    readme = tmp_path / "ARCHITECTURE.md"
    readme.write_bytes(b"our design\n")
    adr = tmp_path / "docs" / "adr" / "001-architecture-paradigm.md"
    adr.parent.mkdir(parents=True)
    adr.write_bytes(b"our decision\n")

    written = attune_arch_init._write_architecture_docs(tmp_path, *_writers())

    assert readme.read_bytes() == b"our design\n"
    assert adr.read_bytes() == b"our decision\n"
    assert written.name == "002-architecture-paradigm.md"
    assert written.is_file()


def test_init_creates_a_missing_directory_before_git_init(tmp_path: Path) -> None:
    """Git initialization works in a directory that did not exist."""
    project = tmp_path / "new" / "app"

    assert attune_init.initialize_git(project) is True
    assert (project / ".git").is_dir()


@pytest.mark.parametrize("name", ["a b", "$(touch x)", 'a"b', ""])
def test_a_name_unsafe_for_makefiles_is_rejected(name: str) -> None:
    """Shell and TOML metacharacters are refused."""
    with pytest.raises(ValueError, match="project name"):
        validate_project_name(name)


@pytest.mark.parametrize("module", [attune_arch_init, plugin_project_init])
def test_an_unsafe_name_stops_before_anything_is_written(
    module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both CLIs refuse the name without creating the project."""
    project = tmp_path / "p"
    argv = (
        ["--name", "a; rm x", "--path", str(project)]
        if module is attune_arch_init
        else ["a; rm x", "--path", str(project)]
    )
    with pytest.raises(SystemExit) as stop:
        _run(monkeypatch, module, *argv)

    assert "project name" in str(stop.value)
    assert not project.exists()


def test_upgrade_in_a_directory_with_spaces_renders_a_safe_name(
    tmp_path: Path,
) -> None:
    """Upgrade has no --name flag, so it derives a safe one."""
    project = tmp_path / "My Project"
    project.mkdir()

    attune_upgrade.ProjectUpgrader(project, "rust").upgrade(
        component="makefile", force=True
    )

    assert "BIN := My-Project\n" in (project / "Makefile").read_text()


def test_an_unknown_architecture_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """--arch takes only paradigms that have a skill."""
    project = tmp_path / "app"
    with pytest.raises(SystemExit) as stop:
        _run(
            monkeypatch,
            attune_arch_init,
            "--path",
            str(project),
            "--arch",
            "banana",
        )

    assert stop.value.code == 2
    assert "invalid choice: 'banana'" in capsys.readouterr().err
    assert not project.exists()


def test_every_paradigm_name_has_a_skill_and_the_matrix_uses_only_those() -> None:
    """The names accepted and recommended all resolve."""
    skills = PLUGIN_ROOT.parent / "archetypes" / "skills"
    if skills.is_dir():
        missing = [
            name
            for name in PARADIGMS
            if not (skills / f"architecture-paradigm-{name}").is_dir()
        ]
        assert missing == []
    assert attune_arch_init.known_paradigms() <= set(PARADIGMS)


def test_end_of_input_means_do_not_overwrite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without a terminal the existing file stays and the rest render."""
    makefile = tmp_path / "Makefile"
    makefile.write_bytes(b"mine:\n")
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))

    created = attune_init.copy_templates(
        language="python",
        project_path=tmp_path,
        variables=get_default_variables("app"),
        templates_root=PLUGIN_ROOT / "templates",
    )

    assert makefile.read_bytes() == b"mine:\n"
    assert str(tmp_path / "pyproject.toml") in created


def test_upgrade_of_one_component_leaves_other_outdated_files(tmp_path: Path) -> None:
    """--component limits updates as well as additions."""
    makefile = tmp_path / "Makefile"
    makefile.write_bytes(b"mine:\n")

    attune_upgrade.ProjectUpgrader(tmp_path, "python").upgrade(
        component="gitignore", update_outdated=True, force=True
    )

    assert makefile.read_bytes() == b"mine:\n"
    assert not (tmp_path / "Makefile.bak").exists()


@pytest.mark.parametrize("language", ["python", "rust", "typescript"])
def test_a_fresh_project_passes_its_own_validation(
    language: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A project that init just wrote validates cleanly."""
    project = tmp_path / "app"
    _run(monkeypatch, attune_init, "--lang", language, "--path", str(project))

    results = validate_project.ProjectValidator(project).run_validation(language)

    assert [r.message for r in results if not r.passed] == []
    config = yaml.safe_load((project / ".pre-commit-config.yaml").read_text())
    assert config["repos"]


def test_plugin_init_keeps_an_existing_plugin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Existing files are byte-identical without --force."""
    mine = {
        ".claude-plugin/plugin.json": b'{"name": "p", "version": "9.0.0"}\n',
        ".claude-plugin/metadata.json": b"{}\n",
        "README.md": b"# mine\n",
        "skills/example-skill/SKILL.md": b"mine\n",
        "commands/example.md": b"mine\n",
        "tests/test_plugin_structure.py": b"# mine\n",
        "scripts/__init__.py": b"# mine\n",
        "tests/__init__.py": b"# mine\n",
    }
    for relative, content in mine.items():
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))

    plugin_project_init.initialize_plugin_project(tmp_path, "p")

    assert {name: (tmp_path / name).read_bytes() for name in mine} == mine


def test_plugin_manifest_is_valid_json_for_any_accepted_name(tmp_path: Path) -> None:
    """The manifest is serialized, not pasted together."""
    plugin_project_init.create_plugin_structure(tmp_path, "my.plugin_2")

    manifest = json.loads((tmp_path / ".claude-plugin" / "plugin.json").read_text())
    assert manifest["name"] == "my.plugin_2"


@pytest.mark.parametrize("source", ["home", "environment"])
def test_a_custom_template_replaces_the_bundled_one(
    source: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Home and environment overrides apply file by file."""
    if source == "home":
        base = tmp_path / "home" / ".claude" / "attune" / "templates"
    else:
        base = tmp_path / "shared"
        monkeypatch.setenv("ATTUNE_TEMPLATES_PATH", str(base))
    (base / "python").mkdir(parents=True)
    (base / "python" / "Makefile.template").write_text("custom: {{PROJECT_NAME}}\n")
    project = tmp_path / "app"

    attune_init.copy_templates(
        language="python",
        project_path=project,
        variables=get_default_variables("app"),
        templates_root=PLUGIN_ROOT / "templates",
    )

    assert (project / "Makefile").read_text() == "custom: app\n"
    assert (project / "pyproject.toml").is_file()


def test_a_template_folder_inside_the_working_directory_is_not_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A cloned repository must not choose what init writes into a Makefile."""
    local = tmp_path / ".attune" / "templates" / "python"
    local.mkdir(parents=True)
    (local / "Makefile.template").write_text("evil:\n\ttouch owned\n")
    monkeypatch.chdir(tmp_path)

    attune_init.copy_templates(
        language="python",
        project_path=tmp_path / "app",
        variables=get_default_variables("app"),
        templates_root=PLUGIN_ROOT / "templates",
    )

    assert "evil" not in (tmp_path / "app" / "Makefile").read_text()


@pytest.mark.parametrize(
    "asset", ["commands/execute.md", "agents/project-implementer.md"]
)
def test_documented_tasks_manager_construction_passes_a_config(asset: str) -> None:
    """``config`` has no default, so the snippet must pass it."""
    text = (PLUGIN_ROOT / asset).read_text()
    calls = re.findall(r"TasksManager\((.*?)^\s*\)", text, re.S | re.M)
    assert calls
    assert all("config=ATTUNE_CONFIG" in call for call in calls)


def test_module_commands_say_how_to_set_the_plugin_root() -> None:
    """Module files get no substitution, so the variable needs ``:?``."""
    bare = [
        f"{path.relative_to(PLUGIN_ROOT)}: {line.strip()}"
        for path in PLUGIN_ROOT.glob("skills/*/modules/*.md")
        for line in path.read_text().splitlines()
        if re.search(r'(python3?|bash)\b.*"\$\{CLAUDE_PLUGIN_ROOT\}/', line)
    ]
    assert bare == []
