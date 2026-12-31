"""Channel agents must drop the hits their parsers refuse.

``parse_lobsters_result``, ``parse_blog_result``, ``parse_websearch_result``
and ``parse_github_result`` return ``None`` for a search hit with no URL.
The agents read WebSearch hits themselves, so the step that runs WebSearch has
to carry the same rule.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tome.channels.discourse import parse_blog_result, parse_lobsters_result
from tome.channels.github import parse_github_result
from tome.channels.web import parse_websearch_result

AGENTS = Path(__file__).parents[2] / "agents"


def _steps(agent: str) -> list[str]:
    """Return the agent's numbered instruction steps."""
    text = (AGENTS / agent).read_text(encoding="utf-8")
    return re.split(r"\n(?=\d+\. )", text)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("agent", "parser", "hit"),
    [
        ("discourse-scanner.md", parse_lobsters_result, ({"title": "no url"},)),
        ("discourse-scanner.md", parse_blog_result, ({"title": "no url"},)),
        ("web-searcher.md", parse_websearch_result, ({"title": "no url"}, "t")),
        ("code-searcher.md", parse_github_result, ({"title": "no url"}, "t")),
    ],
    ids=lambda v: v.__name__ if callable(v) else None,
)
def test_agent_skips_the_hits_the_parser_refuses(
    agent: str, parser, hit: tuple
) -> None:
    assert parser(*hit) is None
    rule = re.compile(r"skip a\s+hit\s+with\s+no\s+URL", re.IGNORECASE)
    assert any("WebSearch" in step and rule.search(step) for step in _steps(agent))
