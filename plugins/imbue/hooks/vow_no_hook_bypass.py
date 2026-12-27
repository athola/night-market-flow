#!/usr/bin/env python3
"""Vow: do not skip git's hooks (Hard layer).

PreToolUse hook that warns, or blocks with ``VOW_SHADOW_MODE=0``, when a
command runs git with its hooks turned off: ``--no-verify`` in any
spelling git accepts, ``git commit -n``, ``SKIP=`` and ``HUSKY=0``, or a
``core.hooksPath`` that points away from the repository.

A failing hook is the finding. An agent that skips it reports a commit
nobody checked. Judged on the words the shell passes, so a search for
``--no-verify`` or a message about it is not a bypass.

Shadow mode is ON by default (warn only). Set VOW_SHADOW_MODE=0 to
switch to full blocking.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from shared.vow_utils import (  # noqa: E402 - hook script must inject sys.path before importing sibling shared/ module
    SHELL_TOOLS,
    emit_vow,
    git_invocations,
)

_HOOKS_PATH = "core.hookspath"
_GLOBAL_VALUE_OPTIONS = frozenset(
    {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env"}
)
#: Short options that take the rest of their bundle, or the next word, as
#: a value. In ``-mn`` the ``n`` is the message.
_VALUE_LETTERS = {"commit": "mFCct", "am": "Cp", "push": "o", "merge": "mFsX"}
#: Short options whose value is only ever attached: ``-S<key>``, ``-u<mode>``.
_ATTACHED_LETTERS = "Su"
#: Subcommands where ``-n`` is ``--no-verify``. It is a dry run for push.
_SHORT_NO_VERIFY = frozenset({"commit", "am"})
_VERIFYING = frozenset({"commit", "push", "merge", "am", "rebase", "pull"})
_LONG_VALUE_OPTIONS = frozenset(
    "--message --file --author --date --template --reuse-message --fixup --squash"
    " --reedit-message --trailer --cleanup --pathspec-from-file --push-option"
    " --repo --receive-pack --exec --onto --strategy --strategy-option".split()
)
_EXPORTED = re.compile(r"(?:^|[\s;&|])export\s+((?:SKIP|HUSKY)=[^\s;&|]*)")


def _is_no_verify(word: str) -> bool:
    """Match ``--no-verify`` or a prefix of it. ``--no-v`` is the shortest."""
    return word.startswith("--no-v") and "--no-verify".startswith(word)


def _skips_in_arguments(subcommand: str, args: Sequence[str]) -> str | None:
    """Return the argument that skips the subcommand's hooks, if any."""
    value_letters = _VALUE_LETTERS.get(subcommand, "")
    index = 0
    while index < len(args) and args[index] != "--":
        word = args[index].rstrip(")`")
        index += 1
        if _is_no_verify(word):
            return word
        if word.startswith("--"):
            index += word in _LONG_VALUE_OPTIONS
            continue
        if not word.startswith("-"):
            continue
        for position, letter in enumerate(word[1:], start=1):
            if letter == "n" and subcommand in _SHORT_NO_VERIFY:
                return word
            if letter in value_letters:
                index += position == len(word) - 1
                break
            if letter in _ATTACHED_LETTERS:
                break
    return None


def _leaves_repository(path: str) -> bool:
    """Whether a hooks path is empty, absolute, or climbs out.

    ``git config core.hooksPath .githooks`` turns hooks on, and is how a
    project installs the ones it tracks.
    """
    return not path or path.startswith(("/", "~")) or ".." in path.split("/")


def _skips_in_config(args: Sequence[str]) -> str | None:
    """Return the ``git config`` write that turns hooks off, if any."""
    for index, word in enumerate(args):
        if word.lower() == _HOOKS_PATH and index + 1 < len(args):
            reads = any(
                a.lstrip("-").startswith(("unset", "get")) for a in args[:index]
            )
            if not reads and _leaves_repository(args[index + 1]):
                return f"{word} {args[index + 1]}"
    return None


def _skips_in_environment(assignments: Sequence[str]) -> str | None:
    """Return the assignment that turns hooks off, if any."""
    for word in assignments:
        name, _, value = word.partition("=")
        if (
            (name == "SKIP" and value)
            or (name == "HUSKY" and value == "0")
            or (name.startswith("GIT_CONFIG_") and _HOOKS_PATH in value.lower())
        ):
            return word
    return None


def hook_bypass(command: str) -> str | None:
    """Return the words that turn git's hooks off in a command, or None."""
    exported = _EXPORTED.findall(command)
    for assignments, words in git_invocations(command):
        index = 0
        while index < len(words) and words[index].startswith("-"):
            option, _, value = words[index].partition("=")
            index += 1
            if option in _GLOBAL_VALUE_OPTIONS and not value and index < len(words):
                value = words[index]
                index += 1
            if option in ("-c", "--config-env") and value.lower().startswith(
                _HOOKS_PATH
            ):
                return f"{option} {value}"
        subcommand = words[index].rstrip(")`") if index < len(words) else ""
        args = words[index + 1 :]
        found = None
        if subcommand in _VERIFYING:
            found = _skips_in_environment(
                [*exported, *assignments]
            ) or _skips_in_arguments(subcommand, args)
        elif subcommand == "config":
            found = _skips_in_config(args)
        if found:
            return found
    return None


def main() -> None:
    """Entry point for the PreToolUse hook."""
    try:
        data = json.loads(sys.stdin.read())
    except (json.JSONDecodeError, OSError):
        sys.exit(0)

    try:
        if data.get("tool_name", "") not in SHELL_TOOLS:
            sys.exit(0)
        found = hook_bypass(data.get("tool_input", {}).get("command", ""))
        if found:
            emit_vow(
                "vow-no-hook-bypass",
                f"Vow violation: `{found}` skips git's hooks (Hard vow). Run the "
                "command without it and fix what the hook reports. If the hook "
                "itself is broken, say so and let the user decide. ",
                f"hooks skipped with {found}",
            )
        sys.exit(0)

    except Exception as exc:  # hook must not crash the agent under any circumstance
        print(f"[vow-no-hook-bypass] internal error: {exc}", file=sys.stderr)
        sys.exit(0)


if __name__ == "__main__":
    main()
