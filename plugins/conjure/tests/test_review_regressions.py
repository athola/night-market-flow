"""Small defects in keyword matching, probing, logging and file patterns."""

from __future__ import annotations

import importlib.util
import json
import logging
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from scripts.delegation_executor import Delegator, main
from scripts.delegation_prompt import _iter_context_files
from scripts.delegation_setup import probe_provider
from scripts.usage_logger import GeminiUsageLogger
from scripts.war_room.hooks import should_suggest_war_room

from scripts import delegation_prompt


def test_vs_does_not_match_the_start_of_a_longer_word() -> None:
    """`vsphere` is a product name and compares nothing."""
    matched = should_suggest_war_room("upgrade the vsphere hosts")["keywords_matched"]

    assert "vs" not in matched


def test_vs_followed_by_a_period_still_matches() -> None:
    """The word boundary must not cost the common spelling `vs.`."""
    matched = should_suggest_war_room("redis vs. memcached")["keywords_matched"]

    assert "vs" in matched


def test_probe_reports_a_model_the_local_runtime_does_not_have(
    tmp_path: Path,
) -> None:
    """Having ollama installed is not enough to serve a delegation."""
    listing = subprocess.CompletedProcess([], 0, stdout="other:7b\n", stderr="")
    with (
        patch("shutil.which", return_value="/usr/bin/ollama"),
        patch("scripts.delegation_setup._probe_version", return_value="1.0.0"),
        patch("scripts.delegation_verify.subprocess.run", return_value=listing),
    ):
        state = probe_provider(Delegator(config_dir=tmp_path), "glimmer")

    assert any("muse-glimmer:30b" in issue for issue in state.issues)


def test_concurrent_loggers_do_not_lose_session_counts(tmp_path: Path) -> None:
    """The slow load widens the read-modify-write gap that dropped updates."""
    with patch("pathlib.Path.home", return_value=tmp_path):
        loggers = [GeminiUsageLogger() for _ in range(4)]
    loggers[0].session_file.write_text(json.dumps({"session_id": "s"}))
    real_load = json.load

    def slow_load(handle: Any) -> Any:
        data = real_load(handle)
        time.sleep(0.05)
        return data

    entry = {"timestamp": "2026-01-01T00:00:00+00:00", "actual_tokens": 1}
    with patch("scripts.usage_logger.json.load", side_effect=slow_load):
        threads = [
            threading.Thread(
                target=logger._update_session_stats,
                args=({**entry, "success": True},),
            )
            for logger in loggers
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

    assert json.loads(loggers[0].session_file.read_text())["total_requests"] == 4


def _tree(root: Path) -> None:
    (root / "src" / "deep" / "deeper").mkdir(parents=True)
    (root / "src" / "node_modules").mkdir()
    for name in (
        "src/top.py",
        "src/deep/mid.py",
        "src/deep/deeper/low.py",
        "src/node_modules/vendored.py",
        "src/deep/server.pem",
    ):
        (root / name).write_text("x\n")


def test_a_recursive_pattern_reaches_every_depth_through_the_filter(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Expansion happens here so that `server.pem` meets the secret filter."""
    _tree(tmp_path)

    with caplog.at_level(logging.WARNING):
        found = _iter_context_files([f"{tmp_path}/src/**/*"])

    assert sorted(p.relative_to(tmp_path).as_posix() for p in found) == [
        "src/deep/deeper/low.py",
        "src/deep/mid.py",
        "src/top.py",
    ]
    assert "server.pem" in caplog.text


def test_a_pattern_matching_nothing_is_warned_for(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A typo in a pattern would otherwise send a prompt with no files."""
    with caplog.at_level(logging.WARNING):
        assert _iter_context_files([f"{tmp_path}/*.rs"]) == []

    assert "*.rs" in caplog.text


def test_fallback_estimate_reads_a_project_below_a_directory_named_build(
    tmp_path: Path,
) -> None:
    """Without leyline, the estimate counted such a project as empty."""
    project = tmp_path / "build" / "project"
    project.mkdir(parents=True)
    (project / "main.py").write_text("x" * 400)
    # A private copy: reloading the shared module would replace the classes
    # that its importers already hold.
    spec = importlib.util.spec_from_file_location(
        "fallback_prompt", delegation_prompt.__file__
    )
    assert spec and spec.loader
    fallback = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"leyline.tokens": None}):
        spec.loader.exec_module(fallback)

    assert fallback.estimate_tokens([str(project)]) == 100


def test_auto_refuses_a_secret_file_without_a_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """A refused file is a usage error on the fallback chain too."""
    secret = tmp_path / ".env"
    secret.write_text("x\n")
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    monkeypatch.setattr(
        sys, "argv", ["delegation_executor", "auto", "hi", "--files", str(secret)]
    )
    with (
        patch.object(Delegator, "verify_service", return_value=(True, [])),
        patch("scripts.delegation_executor.subprocess.run") as spawned,
        pytest.raises(SystemExit) as stopped,
    ):
        main()

    assert stopped.value.code == 2
    assert "holding secrets" in capsys.readouterr().err
    spawned.assert_not_called()


def test_auto_moves_on_when_one_provider_cannot_hold_the_references(
    tmp_path: Path,
) -> None:
    """An inlining provider later in the chain can still take the files."""
    for index in range(900):
        (tmp_path / f"{'n' * 200}{index}.py").write_text("")
    delegator = Delegator(config_dir=tmp_path / "config")
    at_path = next(
        name
        for name, service in delegator.services.items()
        if not service.inline_files and not service.stdin_prompt
    )
    delegator.services = {at_path: delegator.services[at_path]}

    with (
        patch.object(Delegator, "verify_service", return_value=(True, [])),
        patch("scripts.delegation_executor.subprocess.run") as spawned,
    ):
        result = delegator.smart_delegate("hi", [str(tmp_path)])

    assert [a.service for a in result.attempts] == [at_path]
    assert "fewer files" in result.attempts[0].reason
    spawned.assert_not_called()
