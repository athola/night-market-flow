"""Run the label cleanup of /update-labels against a fake ``gh``.

The command's own shell block is executed, so what is tested is what a
session runs. The fake records every call and touches no network.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

COMMAND = Path(__file__).parents[2] / "commands" / "update-labels.md"

FAKE_GH = """#!/bin/sh
echo "$*" >> "$GH_LOG"
case "$1 $2" in
  "issue list") [ "$FAIL_LIST" = 1 ] && exit 1; echo "$ISSUES_WITH_LABEL" ;;
  "pr list") echo "$PRS_WITH_LABEL" ;;
esac
"""


def _cleanup_block() -> str:
    section = COMMAND.read_text().split("### Phase 5", 1)[1].split("### Phase 6")[0]
    match = re.search(r"```bash\n(.*?)```", section, re.DOTALL)
    assert match, "Phase 5 has no bash block"
    return match.group(1)


def _run_cleanup(tmp_path: Path, **env: str) -> list[str]:
    fake = tmp_path / "gh"
    fake.write_text(FAKE_GH)
    fake.chmod(0o755)
    log = tmp_path / "gh.log"
    subprocess.run(
        ["bash", "-c", _cleanup_block()],
        check=False,
        capture_output=True,
        env={"PATH": f"{tmp_path}:/usr/bin:/bin", "GH_LOG": str(log), **env},
    )
    return log.read_text().splitlines()


def _deletions(calls: list[str]) -> list[str]:
    return [call for call in calls if call.startswith("label delete")]


@pytest.mark.parametrize(
    "env",
    [
        {"ISSUES_WITH_LABEL": "1", "PRS_WITH_LABEL": "0"},
        {"ISSUES_WITH_LABEL": "0", "PRS_WITH_LABEL": "1"},
        {"ISSUES_WITH_LABEL": "0", "PRS_WITH_LABEL": "0", "FAIL_LIST": "1"},
    ],
    ids=["on-an-issue", "on-a-pull-request", "lookup-failed"],
)
def test_label_still_in_use_or_unchecked_is_kept(
    tmp_path: Path, env: dict[str, str]
) -> None:
    """Deleting a label removes it from every issue, with no undo."""
    assert _deletions(_run_cleanup(tmp_path, **env)) == []


def test_unused_labels_are_deleted_after_checking_every_state(
    tmp_path: Path,
) -> None:
    """Closed issues lose a deleted label too, so they are counted."""
    calls = _run_cleanup(tmp_path, ISSUES_WITH_LABEL="0", PRS_WITH_LABEL="0")

    assert _deletions(calls) == [
        "label delete enhancement --yes",
        "label delete suggestion --yes",
    ]
    lookups = [c for c in calls if c.startswith(("issue list", "pr list"))]
    assert lookups and all("--state all" in c for c in lookups)


def test_issues_are_listed_in_every_state_without_the_default_limit() -> None:
    """`gh` lists 30 open issues unless told otherwise."""
    phase_one = COMMAND.read_text().split("### Phase 1", 1)[1].split("### Phase 2")[0]

    (listing,) = [ln for ln in phase_one.splitlines() if "gh issue list" in ln]
    assert "--state all" in listing
    assert "--limit 1000" in listing
