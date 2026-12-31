"""Remove credentials and the home directory from text a replay will show.

A replay GIF is shared, and the transcript it types holds whatever the
session saw: keys, tokens, and paths naming the user's account. Every
rule here errs toward hiding too much.

A secret is often broken across lines, by a paste or by two adjacent
message blocks, so the rules run twice: on the text as given, and on a
view with the line breaks between two token characters removed.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Callable, Iterator
from pathlib import Path

__all__ = ["redact", "redact_parts"]

_REDACTED = "[redacted]"

# Shapes that must start a word, each with the literal it begins with. The
# start is judged against the original text, where a line break that the
# joined view removed still separates the words.
_WORD_START_RES = tuple(
    (re.compile(prefix), re.compile(prefix_and_rest))
    for prefix, prefix_and_rest in (
        ("(?:sk|pk|rk)-", r"(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}"),
        ("gh[pousr]_", r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}"),
        ("github_pat_", r"github_pat_\w{20,}"),
        ("xox[abprs]-", r"xox[abprs]-[A-Za-z0-9-]{10,}"),
        ("A[KS]IA", r"A[KS]IA[0-9A-Z]{16}"),
        ("[spr]k_(?:live|test)_", r"[spr]k_(?:live|test)_[A-Za-z0-9]{16,}"),
        ("glpat-", r"glpat-[A-Za-z0-9_-]{16,}"),
        ("AIza", r"AIza[A-Za-z0-9_-]{30,}"),
        ("npm_", r"npm_[A-Za-z0-9]{30,}"),
        ("hf_", r"hf_[A-Za-z0-9]{20,}"),
        # A JSON web token: header, payload and signature.
        ("eyJ", r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}(?:\.[A-Za-z0-9_-]*)?"),
        ("(?i:bearer)", r"(?i:bearer)\s+[A-Za-z0-9._~+/=-]{16,}"),
        # "Basic" is an English word, so what follows has to look like base64.
        (
            "Basic",
            r"Basic\s+(?=[A-Za-z0-9+/]*(?:[0-9+/=]|[a-z][A-Z]))[A-Za-z0-9+/]{8,}={0,2}",
        ),
    )
)

# The rest of a URL after its scheme, read once: a pattern that looked for
# the "@" itself would rescan the text from every "://".
_URL_RE = re.compile(r"""://([^\s'"]*)""")

# Rules whose ``secret`` group is the only part replaced.
_GROUP_RES = (
    # The keyword ends the name, after any prefix: DB_PASSWORD,
    # GITHUB_TOKEN. A match starts only at a word start, so a run of
    # underscores is scanned once, not once per underscore. A prefix
    # stays allowed (PGPASSWORD, dbpass), so the English words ending
    # in "pass" are excluded by name rather than by requiring a
    # separator, which would let those secrets through. The name may be
    # quoted, as a JSON key, and a quoted value is taken whole.
    re.compile(
        r"(?im)(?<!\w)\w*?(?:(?<!by)(?<!com)(?<!sur)(?<!over)(?<!under)"
        r"(?<!tres)pass(?:word|wd|phrase)?|secret|token"
        r"|(?:api|access|private|secret)[_-]?key)"
        r"""(?:\\?["'])?\s*(?:=>|:\s*[|>][+-]?\s*\n|[:=])\s*"""
        r"""(?P<secret>(?:\\"[^"\n]*?(?:\\"|$)"""
        r"""|"(?:\\.|[^"\\\n])*"?"""
        r"""|'(?:\\.|[^'\\\n])*'?)[^\s,;)}\]]*"""
        r"""|(?!\[redacted\])\S+)"""
    ),
    re.compile(
        r"""(?i)authorization["']?\s*[:=]\s*["']?basic\s+(?P<secret>[A-Za-z0-9+/=]+)"""
    ),
    # A flag whose value is the next word. An unquoted value
    # needs a digit, because "--password flag" is ordinary prose.
    re.compile(
        r"(?i)(?<!\S)--?[\w-]*?(?:pass(?:word|wd|phrase)?|secret|token"
        r"|(?:api|access|private|secret)[_-]?key)\s+"
        r"""(?P<secret>"[^"\n]+"|'[^'\n]+'|(?=\S*\d)[^\s'"-]\S{5,})"""
    ),
    # curl -u name:password. A numeric pair is docker's uid:gid.
    re.compile(
        r"""(?<!\S)(?:-u|--user)[ =]?["']?(?!\d+:\d+(?:\s|$))"""
        r"""[^\s:'"]+:(?P<secret>[^\s'"]+)"""
    ),
    re.compile(
        r"(?s)(?P<secret>-----BEGIN [A-Z ]*PRIVATE KEY-----"
        r".*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z))"
    ),
)

_TOKEN_CHAR = r"[A-Za-z0-9_\-+/=.]"
_LINE_BREAK = re.compile(rf"(?<={_TOKEN_CHAR})[ \t]*\r?\n[ \t]*(?={_TOKEN_CHAR})")


def _joined_view(text: str) -> tuple[str, list[int], list[int]]:
    """Drop the line breaks inside token runs.

    Returns the view, and the start of each kept piece in the view and in
    ``text``, which maps a view offset back.
    """
    pieces: list[str] = []
    view_starts = [0]
    text_starts = [0]
    kept_from = 0
    length = 0
    for match in _LINE_BREAK.finditer(text):
        piece = text[kept_from : match.start()]
        pieces.append(piece)
        length += len(piece)
        kept_from = match.end()
        view_starts.append(length)
        text_starts.append(kept_from)
    pieces.append(text[kept_from:])
    return "".join(pieces), view_starts, text_starts


def _home_re() -> re.Pattern[str] | None:
    home = str(Path.home())
    if home in ("", "/"):
        return None
    # Only a whole path component: a home of /Users/al must leave /Users/alex.
    return re.compile(f"(?P<secret>{re.escape(home)})" + r"(?![\w-]|\.\w)")


def _matches(
    view: str, starts_a_word: Callable[[int], bool]
) -> Iterator[tuple[int, int, str]]:
    """Yield (start, end, replacement) for each hit in ``view``."""
    for prefix, shape in _WORD_START_RES:
        done = 0
        for found in prefix.finditer(view):
            start = found.start()
            if start < done or not starts_a_word(start):
                continue
            match = shape.match(view, start)
            if match:
                done = match.end()
                yield start, done, _REDACTED
    for pattern in _GROUP_RES:
        for match in pattern.finditer(view):
            yield (*match.span("secret"), _REDACTED)
    # user:password@ in a URL.
    for match in _URL_RE.finditer(view):
        rest = match.group(1)
        at = rest.rfind("@")
        if at > 0 and ":" in rest[:at].split("/", 1)[0]:
            yield match.start(1), match.start(1) + at, _REDACTED
    home = _home_re()
    if home is not None:
        for match in home.finditer(view):
            yield (*match.span("secret"), "~")


def _spans(text: str) -> list[tuple[int, int, str]]:
    """Return the merged, ordered spans of ``text`` to replace."""

    def starts_a_word(offset: int) -> bool:
        before = text[offset - 1] if offset else " "
        return not (before.isalnum() or before == "_")

    found = list(_matches(text, starts_a_word))
    view, view_starts, text_starts = _joined_view(text)
    if len(view) != len(text):

        def original(offset: int) -> int:
            piece = bisect_right(view_starts, offset) - 1
            return text_starts[piece] + offset - view_starts[piece]

        found.extend(
            (original(start), original(end - 1) + 1, replacement)
            for start, end, replacement in _matches(
                view, lambda offset: starts_a_word(original(offset))
            )
        )

    merged: list[tuple[int, int, str]] = []
    for start, end, replacement in sorted(found):
        if merged and start < merged[-1][1]:
            first, last, previous = merged[-1]
            merged[-1] = (
                first,
                max(last, end),
                previous if previous == replacement else _REDACTED,
            )
        else:
            merged.append((start, end, replacement))
    return merged


def redact_parts(parts: list[str]) -> list[str]:
    """Redact consecutive pieces of one conversation.

    The pieces are scanned as one text, so a secret split between two of
    them is found, and each piece has its share of it replaced.
    """
    spans = _spans("\n".join(parts))
    result: list[str] = []
    offset = 0
    first = 0
    for part in parts:
        end = offset + len(part)
        while first < len(spans) and spans[first][1] <= offset:
            first += 1
        pieces: list[str] = []
        done = 0
        for start, stop, replacement in spans[first:]:
            if start >= end:
                break
            low, high = max(start, offset) - offset, min(stop, end) - offset
            if low < high:
                pieces += [part[done:low], replacement]
                done = high
        result.append("".join(pieces) + part[done:])
        offset = end + 1
    return result


def redact(text: str) -> str:
    """Return ``text`` with credentials and the home directory removed."""
    return redact_parts([text])[0]
