"""Print text that a web page chose without letting it drive the terminal."""

from __future__ import annotations


def printable(value: object) -> str:
    """Return ``value`` with every unprintable character escaped.

    A captured page chooses its title and URL. Raw control characters let
    it redraw the terminal, in a list a person approves captures from.
    """
    return "".join(
        c if c.isprintable() else c.encode("unicode_escape").decode()
        for c in str(value)
    )
