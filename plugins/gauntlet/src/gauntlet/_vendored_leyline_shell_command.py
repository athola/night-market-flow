# Generated from plugins/leyline/src/leyline/shell_command.py by scripts/sync_vendored.py.
# Edit the canonical file and run `python3 scripts/sync_vendored.py`.
"""Read the commands inside a Bash command string, git commits above all.

Standard library only and Python 3.9 compatible: hooks import a copy under
the operator's bare ``python3``. gauntlet and imbue carry copies generated
by ``scripts/sync_vendored.py``; edit this file, never a copy. The two
hand-kept detectors this replaces had drifted and disagreed on which
commands commit.

The harness ``if`` gate admits ``git add . && git commit`` segment by
segment, so each shell segment is tested on its own. A quoted string is one
token, so a separator inside it splits nothing.
"""

from __future__ import annotations

import bisect
import functools
import re
from collections.abc import Iterator

# A segment is read as shell words, left to right, so every word has one
# reading. An unquoted paren starts another command, which covers a
# subshell, a function body and a `case` arm. Each command may open with
# redirections, shell keywords (`then`, `do`, `!`, `time`), variable
# assignments and wrappers with their options. Then git, bare or
# path-qualified, then global options with their values, quoted or not,
# then exactly the commit subcommand (`commit-tree` is not a commit). A
# substitution (`$(...)`, backticks, `<(...)`) is a script of its own,
# inside double quotes too. A command in a parameter default
# (`${X:-git commit}`) and one glued to an empty expansion (`$()git`) are
# not recognized. An earlier regex had two parses per repeated
# flag and backtracked exponentially: 38 repeated `-C` took 46 seconds,
# past the hook timeout the harness treats as allow.
# Runs of characters that mean nothing to each scan, skipped in one match.
_PLAIN_IN_GROUP_RE = re.compile(r"""[^\\`"'$()<>#\n]+""")
_PLAIN_IN_WORD_RE = re.compile(r"""[^\\`"'$()<>#\s]+""")
_PLAIN_IN_COMMAND_RE = re.compile(r"""[^\\"'#<\n&|;]+""")
_SUBSTITUTIONS = ("$(", "`", "<(", ">(")
_QUOTE_OR_ESCAPE_RE = re.compile(r'["\\]')
_GROUP_OPENER_RE = re.compile(r"[$<>]?\(")
_BACKTICK_ESCAPE_RE = re.compile(r"\\([\\`$])")
# `>log`, `2>&1`, `&>log`; when nothing follows, the target is the next word.
_REDIRECTION_RE = re.compile(r"(?:\d+|&)?(?:>>?|<)&?")
_ASSIGNMENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
_GIT_RE = re.compile(r"(?:\S*/)?git")
_COMMIT_RE = re.compile(r"commit(?![\w-])")
_KEYWORDS = frozenset(
    ("{", "!", "if", "then", "elif", "else", "do", "while", "until", "function")
)
# Wrapper to the options that take the next word as their value, and the
# number of operands it reads before the command (`timeout 60`).
_WRAPPERS: dict[str, tuple[frozenset[str], int]] = {
    "env": (frozenset(("-u", "-C", "--unset", "--chdir")), 0),
    "command": (frozenset(), 0),
    "exec": (frozenset(("-a",)), 0),
    "nohup": (frozenset(), 0),
    "time": (frozenset(("-f", "-o")), 0),
    "nice": (frozenset(("-n", "--adjustment")), 0),
    "timeout": (frozenset(("-s", "-k", "--signal", "--kill-after")), 1),
    "xargs": (frozenset(("-a", "-d", "-E", "-I", "-L", "-n", "-P", "-s")), 0),
    "setsid": (frozenset(), 0),
    "flock": (
        frozenset(("-w", "-E", "--wait", "--timeout", "--conflict-exit-code")),
        1,
    ),
    "ionice": (frozenset(("-c", "-n", "-p", "--class", "--classdata")), 0),
    "stdbuf": (frozenset(("-i", "-o", "-e", "--input", "--output", "--error")), 0),
    "watch": (frozenset(("-n", "--interval")), 0),
    "busybox": (frozenset(), 0),
    "sudo": (
        frozenset(
            ("-u", "-g", "-C", "-D", "-h", "-p", "-r", "-t", "-U", "-T", "-R")
            + ("--user", "--group", "--chdir", "--host", "--prompt", "--role")
            + ("--type", "--other-user", "--close-from", "--command-timeout")
        ),
        0,
    ),
}
_GIT_VALUE_OPTIONS = frozenset(("-C", "-c", "--git-dir", "--work-tree", "--namespace"))
# ash and hush are the shells busybox runs as `busybox ash -c '...'`.
_SHELLS = frozenset(("sh", "bash", "zsh", "dash", "ksh", "ash", "hush"))
_SHELL_VALUE_OPTIONS = frozenset(("-o", "+o", "-O", "+O", "--rcfile", "--init-file"))
_UNQUOTE_RE = re.compile(
    r"""'([^']*)'|"((?:\\.|[^"\\])*)"|\\(.)|([^'"\\]+|.)""", re.DOTALL
)
# `bash -c "bash -c '...'"` nests; deeper than this is not a real command.
_MAX_SCRIPT_DEPTH = 3


def _comment_end(text: str, index: int) -> int | None:
    """Return where the comment at index ends, or None when it is no comment.

    A ``#`` opens one only at the start of a word.
    """
    if index and text[index - 1] not in _COMMENT_START_AFTER:
        return None
    line_end = text.find("\n", index)
    return len(text) if line_end == -1 else line_end


def _heredoc_opener(text: str, index: int, delimiters: list[str]) -> int:
    """Return the index after the ``<`` at index, keeping a heredoc's delimiter."""
    if text.startswith("<<<", index):
        return index + 3
    heredoc = _HEREDOC_RE.match(text, index)
    if heredoc is None:
        return index + 1
    delimiters.append(heredoc[1] or heredoc[2] or heredoc[3])
    return heredoc.end()


def _skip_unquoted(text: str, index: int, delimiters: list[str]) -> int:
    """Return the index after a string, comment or heredoc part at index.

    A character that starts none of them is skipped by itself. A newline
    ends the line that opened the pending heredocs, and their bodies follow.
    """
    char = text[index]
    if char == "'":
        closing = text.find("'", index + 1)
        return index + 1 if closing == -1 else closing + 1
    if char == "#":
        return _comment_end(text, index) or index + 1
    if char == "<":
        return _heredoc_opener(text, index, delimiters)
    if char == "\n":
        for delimiter in delimiters:
            index = _heredoc_body_end(text, index + 1, delimiter, None)
        delimiters.clear()
    return index + 1


def _nested_end(text: str, start: int) -> int | None:
    """Return the index after the double quote or paren group at start.

    The group may be ``"..."``, ``$(...)``, ``<(...)``, ``(...)`` or
    backticks, each holding any of the others. One pass with an explicit
    stack: a hook must not run out of Python stack on what it reads.
    Returns None when the group never closes.
    """
    stack: list[str] = []
    backtick: int | None = None  # stack height at the open backtick
    delimiters: list[str] = []
    index = start
    while index < len(text):
        plain = _PLAIN_IN_GROUP_RE.match(text, index)
        if plain:
            index = plain.end()
            continue
        char = text[index]
        quoted = bool(stack) and stack[-1] == '"'
        opener = _GROUP_OPENER_RE.match(text, index)
        if char == "\\":
            index += 2
        elif char == "`" and backtick is not None:
            del stack[backtick:]
            backtick = None
            index += 1
        elif char == (stack[-1] if stack else "") and char in '")':
            stack.pop()
            index += 1
        elif char in '"`':
            if char == "`":
                backtick = len(stack)
            stack.append(char)
            index += 1
        elif opener and (char == "$" or not quoted):
            stack.append(")")
            index = opener.end()
        elif quoted:
            index += 1
        else:
            index = _skip_unquoted(text, index, delimiters)
        if not stack:
            return index
    return None


class _Quoting:
    """Finds where each quoted string of one text ends.

    Once a group fails to close, the text is not what the shell would
    accept, and every later ``"`` is paired with the next one instead.
    Trying the full reading again from each of them would be quadratic.
    """

    def __init__(self, text: str) -> None:
        self.text = text
        self.balanced = True
        self.scripts: list[str] = []  # substitutions read so far

    def group_end(self, start: int) -> int | None:
        """Return the index after the group at start, or None."""
        if not self.balanced:
            return None
        end = _nested_end(self.text, start)
        self.balanced = end is not None
        return end

    def skip(self, index: int) -> int:
        """Return the index after the escape or quoted string at index.

        A quote with no closing quote is a plain character.
        """
        char = self.text[index]
        if char == "\\":
            return index + 2
        if char == "'":
            end = self.text.find("'", index + 1)
            return index + 1 if end == -1 else end + 1
        return self.group_end(index) or _double_quote_end(self.text, index) or index + 1

    def substitution(self, index: int, limit: int) -> int:
        """Keep the script of the substitution at index, return its end.

        One that never closes runs to the limit.
        """
        opener = 1 if self.text[index] == "`" else 2
        end = self.group_end(index)
        script = self.text[index + opener : limit if end is None else end - 1]
        if opener == 1:
            script = _BACKTICK_ESCAPE_RE.sub(r"\1", script)
        self.scripts.append(script)
        return limit if end is None else end

    def double_quoted(self, index: int) -> int:
        """Return the index after a double-quoted string, keeping its scripts."""
        end = self.skip(index)
        index += 1
        while index < end:
            if self.text[index] == "\\":
                index += 2
            elif self.text[index] == "`" or self.text.startswith("$(", index):
                index = self.substitution(index, end)
            else:
                index += 1
        return end


def _read(segment: str) -> tuple[list[list[str]], list[str]]:
    """Return the commands of a segment as typed words, and its substitutions.

    An unquoted paren ends one command and starts the next.
    """
    quoting = _Quoting(segment)
    commands: list[list[str]] = [[]]
    length = len(segment)
    index = 0
    word: int | None = None
    while index <= length:
        char = segment[index] if index < length else " "
        array = char == "(" and word is not None and segment[index - 1] == "="
        if char.isspace() or (char in "()" and not array):
            if word is not None:
                commands[-1].append(segment[word:index])
                word = None
            if char in "()":
                commands.append([])
            index += 1
            continue
        if char == "#" and word is None:
            index = _comment_end(segment, index) or index + 1
            continue
        if word is None:
            word = index
        if array:
            index = quoting.group_end(index) or length
        elif segment.startswith(_SUBSTITUTIONS, index):
            index = quoting.substitution(index, length)
        elif char == '"':
            index = quoting.double_quoted(index)
        elif char in "\\'":
            index = quoting.skip(index)
        else:
            plain = _PLAIN_IN_WORD_RE.match(segment, index)
            index = plain.end() if plain else index + 1
    return commands, quoting.scripts


def _unquote(word: str) -> str:
    """Return the text the shell passes for this word."""
    parts = []
    for single, double, escaped, plain in _UNQUOTE_RE.findall(word):
        if double:
            parts.append(re.sub(r'\\(["\\$`])', r"\1", double))
        else:
            parts.append(single or escaped or plain)
    return "".join(parts)


def _shell_script(words: list[str], index: int) -> str | None:
    """Return the `-c` script of the shell invoked at words[index], or None."""
    index += 1
    while index < len(words) and words[index][:1] in ("-", "+"):
        word = words[index]
        if word in _SHELL_VALUE_OPTIONS:
            index += 2
        elif word[0] == "-" and not word.startswith("--") and "c" in word:
            return _unquote(words[index + 1]) if index + 1 < len(words) else None
        else:
            index += 1
    return None


def _takes_value(word: str, value_options: frozenset[str]) -> bool:
    """Return True if this option word consumes the next word.

    Short options bundle the way getopt reads them: ``-nw 5`` is
    ``-n -w 5``, but in ``-wE`` and ``-w5`` the ``-w`` takes the rest of
    the word as its value. So the first letter that takes a value
    consumes the next word only when nothing follows it in the bundle.
    """
    if word in value_options:
        return True
    if word.startswith("--") or not word.startswith("-"):
        return False
    letters = word[1:]
    for position, letter in enumerate(letters):
        if f"-{letter}" in value_options:
            return position == len(letters) - 1
    return False


# ``-x`` anywhere in a bundle before ``-n``, which takes the rest as its value,
# or any prefix getopt accepts for ``--exec``.
_WATCH_EXEC_RE = re.compile(r"-[^-nx]*x|--exe?c?$")


def _wrapper_script(wrapper: str, words: list[str], index: int) -> str | None:
    """Return the shell script a wrapper runs from a string, or None.

    ``flock FILE -c 'git commit'`` and ``watch 'git commit'`` pass the
    command as one word that the wrapper hands to ``sh -c``, so it has to
    be read as a script, not skipped as an operand.
    """
    rest = words[index + 1 :]
    if wrapper == "flock":
        # flock [options] FILE -c SCRIPT, where -c may also sit among the
        # options. Anything after the lock file that is not -c is argv.
        value_options = _WRAPPERS["flock"][0]
        position, script = 0, None
        while position < len(rest) and rest[position].startswith("-"):
            if rest[position] in ("-c", "--command") and position + 1 < len(rest):
                script = rest[position + 1]
                position += 2
                continue
            position += 2 if _takes_value(rest[position], value_options) else 1
        position += 1  # the lock file
        if (
            script is None
            and position + 1 < len(rest)
            and rest[position] in ("-c", "--command")
        ):
            script = rest[position + 1]
        if script is None:
            # An option this parser does not know can shift the walk, so
            # any -c still yields a candidate. The caller reads the argv
            # too, so a wrong candidate cannot hide a commit.
            for found, word in enumerate(rest[:-1]):
                if word in ("-c", "--command"):
                    script = rest[found + 1]
                    break
        return _unquote(script) if script is not None else None
    if wrapper == "watch":
        value_options = _WRAPPERS["watch"][0]
        position = 0
        while position < len(rest) and rest[position].startswith("-"):
            if _WATCH_EXEC_RE.match(rest[position]):
                return None  # runs argv directly, no shell
            position += 2 if _takes_value(rest[position], value_options) else 1
        return " ".join(_unquote(word) for word in rest[position:]) or None
    return None


def _segment_commands(
    segment: str, depth: int = 0
) -> Iterator[tuple[list[str], list[str]]]:
    """Yield (assignments, words) for each command this segment runs.

    The assignments are the ``NAME=value`` words in front of the command,
    ``env``'s included, and the words start at the command itself, past
    any wrapper. Both are what the shell passes, with the quotes removed.

    A substitution, or a script passed to ``sh -c``, ``bash -c`` or
    ``eval``, is read as commands of its own. ``echo "bash -c 'git
    commit'"`` prints, so its argument is not. A substitution inside a
    script that is itself double-quoted is reported twice.
    """
    # A backslash-newline joins two lines into one command.
    commands, scripts = _read(segment.replace("\\\n", " "))
    if depth < _MAX_SCRIPT_DEPTH:
        for script in scripts:
            yield from _script_commands(script, depth + 1, [])
    for words in commands:
        yield from _command(words, depth)


def _command(words: list[str], depth: int) -> Iterator[tuple[list[str], list[str]]]:
    """Yield the command these typed words run, or those of its script."""
    assignments: list[str] = []
    index = 0
    while index < len(words):
        word = words[index]
        redirection = _REDIRECTION_RE.match(word)
        # The next word is a bare redirection's target, or a function's name.
        if redirection or word in _KEYWORDS:
            pair = word == "function" or (
                redirection is not None and redirection.end() == len(word)
            )
            index += 2 if pair else 1
            continue
        if _ASSIGNMENT_RE.match(word):
            assignments.append(_unquote(word))
            index += 1
            continue
        wrapper = _unquote(word).rsplit("/", 1)[-1]  # /usr/bin/env is env
        if wrapper not in _WRAPPERS:
            break
        script = (
            _wrapper_script(wrapper, words, index)
            if depth < _MAX_SCRIPT_DEPTH
            else None
        )
        # A misread script must not hide the argv, so check both ways. For
        # watch the argv is the script's own words, already read.
        if script is not None:
            yield from _script_commands(script, depth + 1, assignments)
            if wrapper == "watch":
                return
        value_options, operands = _WRAPPERS[wrapper]
        index += 1
        while index < len(words) and words[index].startswith("-"):
            index += 2 if _takes_value(words[index], value_options) else 1
        index += operands
    if index >= len(words):
        return
    # The shell runs 'git', "git" and \git as git, so match what it passes.
    head = _unquote(words[index])
    if head == "eval" or head.rsplit("/", 1)[-1] in _SHELLS:
        if depth >= _MAX_SCRIPT_DEPTH:
            return
        script = (
            " ".join(_unquote(word) for word in words[index + 1 :])
            if head == "eval"
            else _shell_script(words, index)
        )
        if script is not None:
            yield from _script_commands(script, depth + 1, assignments)
        return
    yield assignments, [_unquote(word) for word in words[index:]]


def _script_commands(
    script: str, depth: int, inherited: list[str]
) -> Iterator[tuple[list[str], list[str]]]:
    """Yield each command of a script, with the environment it inherits."""
    code, separators = _code(script)
    for start, end in _segments(code, separators):
        for assignments, words in _segment_commands(code[start:end], depth):
            yield inherited + assignments, words


def _segment_commits(segment: str) -> bool:
    """Return True if this one shell segment runs git commit."""
    for _assignments, words in _segment_commands(segment):
        if not _GIT_RE.fullmatch(words[0]):
            continue
        index = 1
        while index < len(words) and words[index].startswith("-"):
            index += 2 if words[index] in _GIT_VALUE_OPTIONS else 1
        if index < len(words) and _COMMIT_RE.match(words[index]):
            return True
    return False


# `<<EOF`, `<<-EOF`, `<<'EOF'` or `<<"EOF"`, but not a `<<<` here-string.
_HEREDOC_RE = re.compile(
    r"""<<-?[ \t]*(?:'([^'\n]+)'|"([^"\n]+)"|([A-Za-z_][\w.-]*))"""
)
_BODY_SEPARATOR_RE = re.compile(r"&&|\|\||[;|&]")
# A shell on the line that opens a heredoc runs the body, whichever side of
# the `<<` it is on: `bash <<EOF`, `cat <<EOF | sh`.
_SHELL_RE = re.compile(r"(?:^|[\s/;&|(])(?:ba|z|da|k|a)?sh\b")
_COMMENT_START_AFTER = frozenset(" \t\n;&|()")
# A separator outside a heredoc body that ends a commit segment.
_CHAIN = "chain"
# A newline outside a heredoc body. A heredoc message spans lines, so it
# separates segments without ending a commit.
_NEWLINE = "newline"
# A separator inside a heredoc body. A body fed to `bash <<EOF` runs, so
# its lines are scanned as segments, but it never ends a commit message.
_BODY = "body"


def _double_quote_end(command: str, start: int) -> int | None:
    """Return the index after the closing double quote, or None."""
    mark = _QUOTE_OR_ESCAPE_RE.search(command, start + 1)
    while mark:
        if mark.group() == '"':
            return mark.end()
        mark = _QUOTE_OR_ESCAPE_RE.search(command, mark.end() + 1)
    return None


def _heredoc_body_end(
    command: str,
    start: int,
    delimiter: str,
    separators: list[tuple[int, int, str]] | None,
) -> int:
    """Return the end of the body's closing line, recording its separators.

    Quotes and comments mean nothing in a body, so an apostrophe there
    cannot swallow the commands that follow it.
    """
    index = start
    while index < len(command):
        line_end = command.find("\n", index)
        if line_end == -1:
            line_end = len(command)
        if command[index:line_end].strip() == delimiter:
            return line_end
        if separators is not None:
            for match in _BODY_SEPARATOR_RE.finditer(command, index, line_end):
                separators.append((match.start(), match.end(), _BODY))
            if line_end < len(command):
                separators.append((line_end, line_end + 1, _BODY))
        index = line_end + 1
    return len(command)


def _is_redirection(command: str, index: int) -> bool:
    """Return True if the `&` at index is part of `>&`, `<&` or `&>`."""
    return (index > 0 and command[index - 1] in "<>") or command.startswith(
        ">", index + 1
    )


def _separators(
    command: str, text_bodies: list[tuple[int, int]]
) -> list[tuple[int, int, str]]:
    """Return (start, end, kind) for every separator the shell acts on.

    One left-to-right pass: a separator inside quotes, a comment or a
    heredoc body is not a code separator. A quote with no closing quote is
    read as a plain character, so the separators after it still split.
    The (start, end) of each heredoc body that no shell on its opening
    line reads is appended to ``text_bodies``.
    """
    separators: list[tuple[int, int, str]] = []
    quoting = _Quoting(command)
    pending: list[str] = []
    line_start = index = 0
    length = len(command)
    while index < length:
        plain = _PLAIN_IN_COMMAND_RE.match(command, index)
        if plain:
            index = plain.end()
            continue
        char = command[index]
        if char in "\\'\"":
            index = quoting.skip(index)
        elif char == "#":
            index = _comment_end(command, index) or index + 1
        elif char == "<":
            index = _heredoc_opener(command, index, pending)
        elif char == "\n":
            separators.append((index, index + 1, _NEWLINE))
            runs = pending and _SHELL_RE.search(command, line_start, index)
            index += 1
            for delimiter in pending:
                body_start = index
                index = _heredoc_body_end(command, index, delimiter, separators)
                if not runs:
                    text_bodies.append((body_start, index))
                if index < length:
                    separators.append((index, index + 1, _NEWLINE))
                    index += 1
            pending.clear()
            line_start = index
        elif command.startswith(("&&", "||", "|&"), index):
            separators.append((index, index + 2, _CHAIN))
            index += 2
        elif char in ";|" or (char == "&" and not _is_redirection(command, index)):
            separators.append((index, index + 1, _CHAIN))
            index += 1
        else:
            index += 1
    return separators


def _code(command: str) -> tuple[str, list[tuple[int, int, str]]]:
    """Return the command with its text blanked, and its separators.

    A heredoc body is text unless a shell reads it, so a document or a
    commit message that quotes a git command runs none. It is blanked in
    place and every offset still points into the original.
    """
    bodies: list[tuple[int, int]] = []
    separators = _separators(command, bodies)
    pieces = []
    kept = 0
    for start, end in bodies:
        pieces += [command[kept:start], " " * (end - start)]
        kept = end
    return "".join([*pieces, command[kept:]]), separators


def _segments(
    command: str, separators: list[tuple[int, int, str]]
) -> list[tuple[int, int]]:
    """Return (start, end) of every segment, leading whitespace skipped."""
    segments = []
    start = 0
    for sep_start, sep_end, _kind in [*separators, (len(command), 0, "")]:
        segment = command[start:sep_start]
        segments.append((start + len(segment) - len(segment.lstrip()), sep_start))
        start = sep_end
    return segments


# `-F -`, `-qF-`, `--file=-` or `--file -`: the message is read from stdin.
_STDIN_MESSAGE_RE = re.compile(r"\s(?:-[A-Za-z]*F\s*|--file(?:=|\s+))-(?=\s|$)")


@functools.lru_cache(maxsize=8)
def _commits(command: str) -> tuple[tuple[int, int, int], ...]:
    """Return (segment start, message start, end) for every git commit.

    A hook asks for each of these in turn about one command, which is
    read once.
    """
    code, separators = _code(command)
    chain_starts = [start for start, _end, kind in separators if kind == _CHAIN]
    pipeline_starts = [
        (start, end) for start, end, _kind in separators if command[start:end] != "|"
    ]
    commits = []
    for start, end in _segments(code, separators):
        if not _segment_commits(code[start:end]):
            continue
        chain = bisect.bisect_left(chain_starts, start)
        stop = chain_starts[chain] if chain < len(chain_starts) else len(command)
        message_start = start
        if _STDIN_MESSAGE_RE.search(command[start:stop]):
            before = bisect.bisect_left(pipeline_starts, (start, -1))
            pipeline = pipeline_starts[before - 1][1] if before else 0
            feeders = command[pipeline:start]
            message_start = pipeline + len(feeders) - len(feeders.lstrip())
        commits.append((start, message_start, stop))
    return tuple(commits)


def git_commit_offset(command: str) -> int | None:
    """Return where the first git commit segment starts, or None.

    The commit's message, heredoc included, follows this offset, and an
    earlier command in the chain precedes it.
    """
    commits = _commits(command)
    return commits[0][0] if commits else None


def git_commit_spans(command: str) -> list[tuple[int, int]]:
    """Return (message start, end) for every git commit segment.

    The end is the next unquoted ``&&``, ``||``, ``;``, ``|`` or ``&``, so
    a chained command is not read as the message. A newline does not end
    it, nor does a separator inside a heredoc body: a heredoc message spans
    lines. The start is the commit segment, unless the commit reads its
    message from stdin with ``-F -``. Then the message comes from the
    commands piped into it, and the start is the first command of that
    pipeline.
    """
    return [(message_start, stop) for _start, message_start, stop in _commits(command)]


def git_commit_end(command: str) -> int | None:
    """Return where the first git commit segment ends, or None."""
    spans = git_commit_spans(command)
    return spans[0][1] if spans else None


def git_commit_message_offset(command: str) -> int | None:
    """Return where the first git commit's message text can start, or None."""
    spans = git_commit_spans(command)
    return spans[0][0] if spans else None


def is_git_commit(command: str) -> bool:
    """Return True if any segment of the Bash command runs git commit."""
    return git_commit_offset(command) is not None


def command_invocations(command: str) -> list[tuple[list[str], list[str]]]:
    """Return (assignments, words) for every command a Bash command runs.

    The words start at the command's name, past wrappers such as ``sudo``,
    and are what the shell passes, with the quotes removed. A name holding
    a ``$`` or a backtick is left as typed, since only the shell can
    expand it.
    """
    return list(_script_commands(command, 0, []))


def git_invocations(command: str) -> list[tuple[list[str], list[str]]]:
    """Return (assignments, arguments) for every git a Bash command runs."""
    return [
        (assignments, words[1:])
        for assignments, words in command_invocations(command)
        if _GIT_RE.fullmatch(words[0])
    ]
