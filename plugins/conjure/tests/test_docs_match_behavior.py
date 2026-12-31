"""Claims the conjure documents make that the code can check."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

PLUGIN = Path(__file__).resolve().parents[1]
CORE = PLUGIN / "skills" / "delegation-core"


def _read(relative: str) -> str:
    return (PLUGIN / relative).read_text(encoding="utf-8")


def test_the_executor_runs_from_the_repository_root() -> None:
    """The documents no longer tell a reader that it cannot."""
    listed = subprocess.run(
        [sys.executable, str(PLUGIN / "scripts/delegation_executor.py"), "--help"],
        cwd=PLUGIN.parents[1],
        capture_output=True,
        check=False,
        timeout=60,
    )

    assert listed.returncode == 0
    assert "ModuleNotFoundError" not in (CORE / "shared-shell-execution.md").read_text()


def test_docs_do_not_claim_verify_passes_without_the_local_model() -> None:
    """`verify` fails until the model is pulled, so an OK sample misleads."""
    assert "`glimmer: OK`" not in (CORE / "shared-shell-execution.md").read_text()


def test_docs_do_not_claim_a_broken_config_is_swallowed() -> None:
    """A malformed config is reported to the user at warning level."""
    assert (
        "swallowed at debug" not in (CORE / "modules/observed-failures.md").read_text()
    )


def test_the_status_script_the_gemini_module_names_exists() -> None:
    """The module once sent readers to a script that was never shipped."""
    named = re.findall(
        r"`([^`]*status\.sh)`",
        _read("skills/gemini-delegation/modules/gemini-specifics.md"),
    )

    assert named
    for path in named:
        relative = re.sub(r"^\$\{CLAUDE_PLUGIN_ROOT[^}]*\}/", "", path)
        assert (PLUGIN / relative).is_file(), path


def test_files_read_without_substitution_guard_the_plugin_root() -> None:
    """Outside a SKILL.md body an unset variable would run `/scripts/...`."""
    bare = [
        f"{path.relative_to(PLUGIN)}:{number}"
        for path in PLUGIN.glob("skills/**/*.md")
        if path.name != "SKILL.md"
        for number, line in enumerate(path.read_text().splitlines(), 1)
        if "${CLAUDE_PLUGIN_ROOT}/" in line
    ]

    assert bare == []


def test_quota_documentation_examples_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Runs the page's sample against the tracker it describes."""
    document = _read("docs/quota-tracking.md")
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    from scripts.quota_tracker import GeminiQuotaTracker  # noqa: PLC0415 - reads the patched home

    blocks = re.findall(r"```python\n(.*?)```", document, re.DOTALL)
    example = next(b for b in blocks if "def test_status" in b)
    namespace: dict[str, Any] = {"GeminiQuotaTracker": GeminiQuotaTracker}
    exec(example, namespace)  # noqa: S102 - the documentation under test  # nosec B102
    namespace["test_status_turns_critical_at_the_request_limit"]()

    assert "healthy, warnings" not in document
    assert "Configuration is valid" not in document
