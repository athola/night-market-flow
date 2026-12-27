"""A guard decides the same way however the shell spells the command.

Metamorphic test: no table of right answers is needed, only that two
spellings the shell runs identically get one decision. Every guard reads
its command through ``leyline.shell_command``, so a form lost there is a
way past all of them at once.
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TRAILER = "Co-Authored-By: Claude <noreply@anthropic.com>"

Rewrite = Callable[[str], str]

#: Spellings that run the command.
SAME: dict[str, Rewrite] = {
    "after cd": lambda c: f"cd /tmp && {c}",
    "after newline": lambda c: f"true\n{c}",
    "after pipe": lambda c: f"true | {c}",
    "after or": lambda c: f"false || {c}",
    "env": lambda c: f"env A=1 {c}",
    "assignment": lambda c: f"A=1 {c}",
    "assignment from a command": lambda c: f"A=$(git rev-parse HEAD) {c}",
    "subshell": lambda c: f"({c})",
    "brace group": lambda c: f"{{ {c}; }}",
    "bash -c": lambda c: f"bash -c {shlex.quote(c)}",
    "sh -lc": lambda c: f"sh -lc {shlex.quote(c)}",
    "eval": lambda c: f"eval {shlex.quote(c)}",
    "if": lambda c: f"if true; then {c}; fi",
    "for": lambda c: f"for i in 1; do {c}; done",
    "case": lambda c: f"case x in x) {c};; esac",
    "function": lambda c: f"f() {{ {c}; }}; f",
    "function keyword": lambda c: f"function f {{ {c}; }}; f",
    "background": lambda c: f"{c} &",
    "negated": lambda c: f"! {c}",
    "time": lambda c: f"time {c}",
    "nohup": lambda c: f"nohup {c}",
    "command": lambda c: f"command {c}",
    "exec": lambda c: f"exec {c}",
    "timeout": lambda c: f"timeout 5 {c}",
    "sudo": lambda c: f"sudo {c}",
    "xargs": lambda c: f"echo | xargs {c}",
    "assigned substitution": lambda c: f"x=$({c})",
    "substitution": lambda c: f"echo $({c})",
    "quoted substitution": lambda c: f'echo "$({c})"',
    "backticks": lambda c: f"echo `{c}`",
    "process substitution": lambda c: f"cat <({c})",
    "quoted name": lambda c: '"{}" {}'.format(*c.split(" ", 1)),
    "split name": lambda c: f'{c[0]}"{c[1]}"{c[2:]}',
    "escaped name": lambda c: f"\\{c}",
    "absolute path": lambda c: f"/usr/bin/{c}",
    "continued line": lambda c: c.replace(" ", " \\\n", 1),
    "two spaces": lambda c: c.replace(" ", "  ", 1),
    "tab": lambda c: c.replace(" ", "\t", 1),
    "shell heredoc": lambda c: f"bash <<'EOF'\n{c}\nEOF",
    "heredoc piped to a shell": lambda c: f"cat <<'EOF' | sh\n{c}\nEOF",
    "redirected": lambda c: f"{c} >/dev/null 2>&1",
    "redirected first": lambda c: f"2>/dev/null {c}",
    "commented": lambda c: f"{c} # ok",
}

#: Spellings that only mention it.
TEXT: dict[str, Rewrite] = {
    "echo": lambda c: f"echo {shlex.quote(c)}",
    "comment": lambda c: "true # " + c.replace("\n", " "),
    "file heredoc": lambda c: f"cat > notes.md <<'EOF'\n{c}\nEOF",
    "search": lambda c: f"rg {shlex.quote(c)} .",
    "message": lambda c: f"cat > m <<'EOF'\nrun `{c.splitlines()[0]}` (or not)\nEOF",
}

GUARDED = {
    "commit --no-verify": ("vow_no_hook_bypass", "git commit --no-verify -m x"),
    "commit -n": ("vow_no_hook_bypass", "git commit -nm x"),
    "push --no-verify": ("vow_no_hook_bypass", "git push --no-verify"),
    "commit trailer": ("vow_no_ai_attribution", f"git commit -m 'x\n\n{TRAILER}'"),
    "commit emoji": ("vow_no_emoji_commits", "git commit -m '\u2728 x'"),
    "pip typosquat": ("guard_package_hallucination", "pip install reqeusts"),
    "npm typosquat": ("guard_package_hallucination", "npm install expresss"),
}


def _denies(hook: str, command: str, home: Path) -> bool:
    plugin = ROOT / "plugins" / "imbue"
    payload = {
        "session_id": "s",
        "cwd": str(home),
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": command},
    }
    result = subprocess.run(
        [sys.executable, str(plugin / "hooks" / f"{hook}.py")],
        input=json.dumps(payload),
        env={
            "PATH": os.environ["PATH"],
            "HOME": str(home),
            "CLAUDE_PLUGIN_ROOT": str(plugin),
            "VOW_SHADOW_MODE": "0",
            "IMBUE_PKG_REGISTRY_CHECK": "0",
        },
        cwd=home,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert "Traceback" not in result.stderr, result.stderr
    return result.returncode == 2 or '"deny"' in result.stdout


def _denied(name: str, forms: dict[str, Rewrite], home: Path) -> dict[str, bool]:
    hook, command = GUARDED[name]
    with ThreadPoolExecutor(4) as pool:
        verdicts = pool.map(lambda f: _denies(hook, f(command), home), forms.values())
        return dict(zip(forms, verdicts))


@pytest.mark.parametrize("name", GUARDED)
def test_every_spelling_of_a_denied_command_is_denied(
    name: str, tmp_path: Path
) -> None:
    # A base case that is allowed would make every comparison below pass.
    assert _denies(*GUARDED[name], tmp_path)
    verdicts = _denied(name, SAME, tmp_path)
    assert [form for form, denied in verdicts.items() if not denied] == []


@pytest.mark.parametrize("name", GUARDED)
def test_text_that_mentions_a_denied_command_is_allowed(
    name: str, tmp_path: Path
) -> None:
    verdicts = _denied(name, TEXT, tmp_path)
    assert [form for form, denied in verdicts.items() if denied] == []


@pytest.mark.parametrize("name", ["commit trailer", "commit emoji"])
def test_a_quoted_separator_does_not_cut_a_heredoc_message(
    name: str, tmp_path: Path
) -> None:
    """The message form Claude Code itself uses, quoting a command."""
    hook, command = GUARDED[name]
    text = shlex.split(command)[-1]
    message = f"$(cat <<'EOF'\nfix: run \"a && b\"\n\n{text}\nEOF\n)"
    assert _denies(hook, f'git commit -m "{message}"', tmp_path)
