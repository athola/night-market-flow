"""Split the shell in a workflow `run:` step far enough to judge it.

This is a reader for two questions, which commands run and which are piped,
so quotes, substitutions, comments and here-documents are skipped over. A
construct it does not know yields fewer commands, never an invented one.
"""

from __future__ import annotations

import re
import shlex

_HEREDOC = re.compile(
    r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?^\s*\2\s*$", re.DOTALL | re.MULTILINE
)
_EXPRESSION = re.compile(r"\$\{\{.*?\}\}", re.DOTALL)
_CONDITIONS = {"if", "elif", "while", "until", "!"}
_KEYWORDS = _CONDITIONS | {"then", "else", "do", "{", "(", "sudo", "time", "exec"}
_ASSIGNMENT = re.compile(r"\w+=")


def _skip(text: str, i: int) -> int:
    """Return the index just past the quote or substitution that opens at i."""
    if text[i] == "\\":
        return i + 2
    if text[i] in "'\"`":
        quote, i = text[i], i + 1
        while i < len(text) and text[i] != quote:
            i = i + 1 if quote == "'" or text[i] not in "\\$" else _skip(text, i)
        return i + 1
    if text.startswith("$(", i):
        i += 2
        depth = 1
        while i < len(text) and depth:
            if text[i] in "\\'\"`" or text.startswith("$(", i):
                i = _skip(text, i)
                continue
            depth += {"(": 1, ")": -1}.get(text[i], 0)
            i += 1
        return i
    return i + 1


def pipelines(script: str) -> list[list[str]]:
    """Return each command of a script as its list of piped stages."""
    text = _EXPRESSION.sub("$EXPR", script)
    text = _HEREDOC.sub(r"\3", text).replace("\\\n", " ")
    found: list[list[str]] = []
    stages: list[str] = []
    start = i = 0

    def close(end: int) -> None:
        stages.append(text[start:end].strip())
        found.append([s for s in stages if s])
        stages.clear()

    while i < len(text):
        char = text[i]
        if char == "#" and (i == 0 or text[i - 1].isspace()):
            end = text.find("\n", i)
            end = len(text) if end < 0 else end
            text = text[:i] + text[end:]
        elif text[i : i + 2] in ("&&", "||"):
            close(i)
            i += 2
            start = i
        elif char == "|":
            stages.append(text[start:i].strip())
            i += 2 if text.startswith("|&", i) else 1
            start = i
        elif char in ";\n":
            # A pipeline may continue on the line after its `|`.
            if char == ";" or stages == [] or text[start:i].strip():
                close(i)
                start = i + 1
            i += 1
        else:
            i = _skip(text, i)
    close(len(text))
    return [stage for stage in found if stage]


def words(command: str) -> list[str]:
    """Return a command's words without keywords, `sudo` or assignments."""
    try:
        parts = shlex.split(command)
    except ValueError:
        return []
    while parts and (parts[0] in _KEYWORDS or _ASSIGNMENT.match(parts[0])):
        parts.pop(0)
    return parts


def is_condition(command: str) -> bool:
    """Tell whether the command's exit status is being tested on purpose."""
    return command.split(None, 1)[0] in _CONDITIONS
