"""Feature: a command that turns git's hooks off is named.

``skills/vow-enforcement`` listed this vow as hook-enforced for months
while no hook enforced it, so each spelling here once passed unseen.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parents[3] / "hooks"
sys.path.insert(0, str(HOOKS))

from vow_no_hook_bypass import (  # noqa: E402 - hooks/ must join sys.path above first
    hook_bypass,
)

BYPASSES = [
    "git commit --no-verify -m x",
    "git commit -m x --no-verify",
    "git commit --no-veri -m x",
    "git commit -n -m x",
    "git commit -anm x",
    "git commit -m x -n",
    "git commit -m 'a' -an",
    "git -C sub commit -n -m x",
    "git push --no-verify",
    "git push origin HEAD --no-v",
    "git merge --no-verify topic",
    "git rebase --no-verify main",
    "git am -n fix.patch",
    "SKIP=ruff git commit -m x",
    "SKIP=ruff,mypy git push",
    "env SKIP=ruff git commit -m x",
    "HUSKY=0 git commit -m x",
    "export SKIP=ruff && git commit -m x",
    "git -c core.hooksPath=/dev/null commit -m x",
    "git -c core.hookspath= commit -m x",
    "git --config-env=core.hooksPath=EMPTY commit -m x",
    "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath "
    "GIT_CONFIG_VALUE_0=/dev/null git commit -m x",
    "git config core.hooksPath /dev/null",
    "git config --global core.hooksPath ''",
    "git config set core.hooksPath /tmp/none",
    "git add . && git commit -nm x",
    "sh -c 'git commit --no-verify -m x'",
    "SKIP=ruff bash -c 'git commit -m x'",
    "bash <<EOF\ngit commit --no-verify -m x\nEOF",
    "(git commit -m x --no-verify)",
    "timeout 60 git push --no-verify",
    "'git' commit '--no-verify' -m x",
]

ALLOWED = [
    "git commit -m x",
    "git commit -m 'docs: explain --no-verify'",
    "git commit -m --no-verify",
    "git commit --message --no-verify",
    "git commit -mn",
    "git commit -m n",
    "git commit -Sn -m x",
    "git commit -m x -- -n",
    "git commit --no-edit --amend",
    "git push -n",
    "git push --dry-run",
    "git merge -n topic",
    "git log -n 5",
    "git cherry-pick -n abc123",
    "git config core.hooksPath",
    "git config core.hooksPath .githooks",
    "git config --unset core.hooksPath",
    "git config --get core.hooksPath /x",
    "rg -- '--no-verify' docs",
    "grep -rn 'git commit --no-verify' docs",
    "echo 'git commit --no-verify'",
    "SKIP=1 make test",
    "SKIP= git commit -m x",
    "SKIP=ruff git status",
    "cat > notes.md <<'EOF'\ngit commit --no-verify\nEOF",
    "git commit -F - <<'EOF'\nfix: refuse\n\ngit commit --no-verify\nEOF",
    "gh pr create --body 'never use --no-verify'",
    "",
]


@pytest.mark.parametrize("command", BYPASSES)
def test_a_bypass_is_named(command: str) -> None:
    assert hook_bypass(command)


@pytest.mark.parametrize("command", ALLOWED)
def test_other_commands_pass(command: str) -> None:
    """Each false alarm teaches the reader to ignore the next one."""
    assert hook_bypass(command) is None


def _run(payload: str, **env: str) -> subprocess.CompletedProcess[str]:
    base = {k: v for k, v in os.environ.items() if k != "VOW_SHADOW_MODE"}
    return subprocess.run(
        [sys.executable, str(HOOKS / "vow_no_hook_bypass.py")],
        input=payload,
        env={**base, **env},
        capture_output=True,
        text=True,
        check=False,
    )


def _bash(command: str) -> str:
    return json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})


def test_it_warns_by_default_and_blocks_when_enforced() -> None:
    payload = _bash("git commit --no-verify -m x")

    warned = json.loads(_run(payload).stdout)["hookSpecificOutput"]
    blocked = json.loads(_run(payload, VOW_SHADOW_MODE="0").stdout)[
        "hookSpecificOutput"
    ]

    assert "permissionDecision" not in warned
    assert "--no-verify" in warned["additionalContext"]
    assert blocked["permissionDecision"] == "deny"


@pytest.mark.parametrize("payload", ["", "not json", '{"tool_name": "Bash"}'])
def test_a_malformed_payload_is_ignored(payload: str) -> None:
    done = _run(payload)
    assert (done.returncode, done.stdout) == (0, "")
