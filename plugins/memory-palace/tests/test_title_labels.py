"""Titles behind a label, and lines that are a label and a value.

A summary of a page often opens with fields. ``**Title:** X`` holds the
title and was stored with its label. ``**total_count:** 1`` holds no title
and was stored as one, as was the ``<fetched-web-content>`` tag the fetch
tool wraps a page in: 220 of 1,123 entries in one index were that tag.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from memory_palace.corpus.index_promoter import propose_title_repairs
from memory_palace.corpus.titles import labelled_title, looks_like_title

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hooks"))
from web_research_handler import extract_title_from_content

_URL = "https://arxiv.org/html/2411.07479v1"
_LONG = '**Title:** "Developers Are Victims Too: A Comprehensive Analysis of The VS Code Extension Ecosystem"'


@pytest.mark.parametrize(
    ("line", "title"),
    [
        ("**Title:** SQLite is Enough", "SQLite is Enough"),
        ('**Title (verbatim):** "An Empirical Study"', "An Empirical Study"),
        ("**title**: Ruler", "Ruler"),
        ("**Authors:** Two People", None),
        ("**Title page layout**", None),
        ("**Subtitle:** Part two", None),
        ("Title: a history of naming", None),
        ("** :** x", None),
        ("** **: x", None),
    ],
)
def test_only_a_title_field_is_unwrapped(line: str, title: str | None) -> None:
    """The label has to be emphasized and to say title."""
    assert labelled_title(line) == title


@pytest.mark.parametrize(
    "line",
    ["<fetched-web-content>", "**total_count:** 1", "**Date:** 21 May 2026 (v1)"],
)
def test_a_tag_or_a_field_is_not_a_title(line: str) -> None:
    """Both are the shape of the answer rather than the name of the page."""
    assert not looks_like_title(line)


@pytest.mark.parametrize(
    "line",
    [
        "**Harbor: a report**",
        "<T> in Rust generics",
        "*args and **kwargs in Python",
        "PromptShield Home: Ambient Defense",
    ],
)
def test_ordinary_titles_with_the_same_marks_survive(line: str) -> None:
    """A colon, an angle bracket or a star does not make a field."""
    assert looks_like_title(line)


def test_capture_reads_past_the_wrapper_and_the_fields() -> None:
    """The next line that names the page wins."""
    content = "<fetched-web-content>\n**Date:** May 2026\n**Title:** Real Name\n"
    assert extract_title_from_content(content, _URL) == "Real Name"


@pytest.mark.parametrize(
    ("stored", "repaired"),
    [
        (_LONG, _LONG[len('**Title:** "') : -1]),
        ("**Title:** Short Name", "Short Name"),
        ("<fetched-web-content>", "2411.07479V1"),
        (("**Title:** " + "word " * 30)[:100], "2411.07479V1"),
    ],
    ids=["exactly-100-chars", "short", "wrapper-tag", "cut-at-100"],
)
def test_repair_prefers_the_title_the_entry_already_holds(
    stored: str, repaired: str
) -> None:
    """A URL slug replaced a whole title that was 100 characters long.

    That length also means "cut by the old extractor", and a closing quote
    is what shows this one was not.
    """
    index = {"entries": {"k": {"title": stored, "url": _URL}}}
    (proposal,) = propose_title_repairs(index)
    assert proposal.changes == {"title": repaired}
    index["entries"]["k"].update(proposal.changes)
    assert propose_title_repairs(index) == []
