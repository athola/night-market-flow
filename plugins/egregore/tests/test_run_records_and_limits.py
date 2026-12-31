"""What a run leaves behind, and what it reads from the outside."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import conventions
import handoff_gate
import manifest
import night_run
import pytest
import window

from tests.test_handoff_gate import GOOD_HANDOFF, write_item
from tests.test_night_run import HANDOFF, FakeRunner


def test_an_unlisted_untracked_file_stops_the_item_short_of_ready(
    tmp_path: Path,
) -> None:
    """The suite would pass on a file the branch does not hold."""
    runner = FakeRunner({"status --porcelain": (0, "?? a/helper.py\n")})
    result = night_run.ItemResult(item="NS-001", status="ready")

    record, stopped = night_run._suite_on_committed_tree(
        runner, tmp_path, HANDOFF, result
    )

    assert stopped is not None
    assert stopped[0] == "uncommitted_files"
    assert "a/helper.py" in stopped[1]
    assert record["skipped"]
    assert not any("pytest" in call or "clean" in call for call in runner.calls)


def test_an_untracked_file_outside_the_allowlist_is_left_to_the_suite(
    tmp_path: Path,
) -> None:
    runner = FakeRunner({"status --porcelain": (0, "?? .venv/marker\n")})
    result = night_run.ItemResult(item="NS-001", status="ready")

    _, stopped = night_run._suite_on_committed_tree(runner, tmp_path, HANDOFF, result)

    assert stopped is None


def test_a_resume_keeps_the_earlier_proof(tmp_path: Path) -> None:
    first = night_run.ItemResult(item="NS-001", status="parked", committed=["T1"])
    night_run.write_proof(tmp_path, first)
    second = night_run.ItemResult(item="NS-001", status="ready")

    path = night_run.write_proof(tmp_path, second)
    night_run.write_proof(tmp_path, second)

    assert "- T1" in (tmp_path / "proof-1.md").read_text()
    assert (tmp_path / "proof-2.md").exists()
    assert "proof-1.md" in path.read_text()


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Claude AI usage limit reached|1767225600", "rate_limit"),
        ("API Error: Your credit balance is too low", "spend_limit"),
    ],
)
def test_a_refusal_marker_is_classified(text: str, kind: str) -> None:
    assert window.classify(text) == kind
    with pytest.raises(night_run.UsageLimited):
        night_run._raise_if_usage_limited(night_run.Completed(1, text))


@pytest.mark.parametrize("key", ["max_attempts_per_task", "claude_token_ceiling"])
def test_a_budget_key_left_empty_is_refused(tmp_path: Path, key: str) -> None:
    body = GOOD_HANDOFF.replace("budget:\n", f"budget:\n  {key}:\n")
    body = "\n".join(
        line for line in body.splitlines() if not (line.strip().startswith(f"{key}: "))
    )

    result = handoff_gate.check_item(write_item(tmp_path, **{"handoff.md": body}))

    assert any(f"budget.{key}" in problem for problem in result.problems)


def test_the_configured_attempt_limit_reaches_new_items(tmp_path: Path) -> None:
    path = tmp_path / "manifest.json"
    (tmp_path / "config.json").write_text(
        json.dumps({"pipeline": {"max_attempts_per_step": 1}})
    )
    base = ["--manifest", str(path)]

    manifest.main([*base, "init", "--prompt", "one"])
    manifest.main([*base, "add", "--source", "prompt", "--ref", "two"])
    manifest.main([*base, "fail", "wrk_001", "--reason", "red"])

    first, second = manifest.load_manifest(path).work_items
    assert first.status == "failed"
    assert second.max_attempts == 1


def test_continuations_are_counted(tmp_path: Path) -> None:
    path = tmp_path / "manifest.json"
    base = ["--manifest", str(path)]
    manifest.main([*base, "init", "--prompt", "one"])

    manifest.main([*base, "continue"])

    assert manifest.load_manifest(path).continuation_count == 1


def test_a_modified_document_is_not_reported_as_new(tmp_path: Path) -> None:
    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    git("config", "user.email", "t@example.invalid")
    git("config", "user.name", "T")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/old.md").write_text("old\n")
    git("add", "-A")
    git("commit", "-qm", "base")
    (tmp_path / "docs/old.md").write_text("changed\n")
    (tmp_path / "docs/new.md").write_text("new\n")
    files = [tmp_path / "docs/old.md", tmp_path / "docs/new.md"]

    findings = conventions.check_doc_consolidation(files, tmp_path, base="main")

    assert [f.file.name for f in findings] == ["new.md"]
