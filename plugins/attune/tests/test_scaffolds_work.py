"""A freshly generated project passes the checks it ships with."""

from __future__ import annotations

import importlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import attune_init

if sys.version_info >= (3, 11):
    import tomllib
else:
    tomllib = pytest.importorskip("tomli")


def _generate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, lang: str) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("ATTUNE_TEMPLATES_PATH", raising=False)
    project = tmp_path / "my-app"
    monkeypatch.setattr(
        sys, "argv", ["attune_init", "--lang", lang, "--path", str(project)]
    )
    attune_init.main()
    return project


def test_python_project_tests_pass_and_its_console_script_imports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pytest exits 5 with nothing to collect, which failed the hook and CI."""
    project = _generate(monkeypatch, tmp_path, "python")
    env = {**os.environ, "PYTHONPATH": str(project / "src")}

    run = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert run.returncode == 0, run.stdout + run.stderr

    scripts = tomllib.loads((project / "pyproject.toml").read_text())["project"][
        "scripts"
    ]
    for target in scripts.values():
        module, function = target.split(":")
        monkeypatch.syspath_prepend(str(project / "src"))
        assert callable(getattr(importlib.import_module(module), function))


def test_python_publishing_and_coverage_settings_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every index, coverage file and classifier the files name is real."""
    project = _generate(monkeypatch, tmp_path, "python")
    config = tomllib.loads((project / "pyproject.toml").read_text())

    indexes = {index["name"] for index in config["tool"]["uv"]["index"]}
    named = re.findall(r"--index (\S+)", (project / "Makefile").read_text())
    assert named and set(named) <= indexes
    assert not [c for c in config["project"]["classifiers"] if "License" in c]
    workflow = (project / ".github" / "workflows" / "test.yml").read_text()
    assert "--cov-report=xml" in workflow


def test_every_typescript_script_has_the_files_it_needs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Checks files only; npm packages are not installed here."""
    project = _generate(monkeypatch, tmp_path, "typescript")
    package = json.loads((project / "package.json").read_text())
    scripts = package["scripts"]
    needs = {
        "eslint": [".eslintrc.cjs"],
        "vite": ["index.html", "src/main.tsx", "src/App.tsx"],
        "tsc": ["tsconfig.json"],
        "vitest": ["tests/hello.test.ts"],
    }

    for name, command in scripts.items():
        for tool, files in needs.items():
            if re.search(rf"\b{tool}\b", command):
                missing = [f for f in files if not (project / f).is_file()]
                assert missing == [], f"{name}: {command}"
    assert scripts["test"] == "vitest run"
    assert "@vitest/coverage-v8" in package["devDependencies"]
    assert "main" not in package and "types" not in package
    assert "import React " not in (project / "src" / "App.tsx").read_text()
    for workflow in (project / ".github" / "workflows").glob("*.yml"):
        text = workflow.read_text()
        # A new project has no lockfile, and setup-node fails without one.
        cache = [line for line in text.splitlines() if "cache:" in line]
        assert cache and all("hashFiles(" in line for line in cache), workflow.name
        # The cache step asks pnpm or yarn for its folder, so they come first.
        enabled = text.index("corepack enable")
        assert enabled < text.index("actions/setup-node"), workflow.name


def test_rust_keeps_the_lock_file_that_install_requires(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``cargo install --locked`` pins nothing without a tracked lock file."""
    project = _generate(monkeypatch, tmp_path, "rust")

    ignored = subprocess.run(
        ["git", "check-ignore", "-q", "Cargo.lock"], cwd=project, check=False
    )
    assert ignored.returncode == 1
