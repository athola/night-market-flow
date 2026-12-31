"""Envelopes and findings are written by models, and are read tolerantly."""

from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import patch

import pytest

from tome.channels.github import parse_github_result
from tome.channels.http import Response
from tome.channels.paper import read_papers
from tome.channels.triz import formulate_contradiction
from tome.models import Finding
from tome.output.citations import format_citation
from tome.session import SessionManager
from tome.synthesis.quality import channel_outcomes, identify_gaps, parse_envelope
from tome.synthesis.ranker import compute_relevance_score

PLUGIN = Path(__file__).resolve().parents[2]


def _read(relative: str) -> str:
    return (PLUGIN / relative).read_text(encoding="utf-8")


def _finding(**overrides: object) -> Finding:
    fields: dict = {
        "source": "arxiv",
        "channel": "academic",
        "title": "T",
        "url": "https://openalex.org/W1",
        "relevance": 0.5,
        "summary": "s",
    }
    return Finding(**{**fields, **overrides})


def _web_envelope(error_kind: str, result_count: int) -> dict:
    return {
        "channel": "web",
        "findings": [],
        "errors": [{"kind": error_kind, "source": "you-mcp", "message": "m"}],
        "metadata": {
            "queries": [
                {"source": "canary", "query": "rfc", "result_count": 1},
                {"source": "websearch", "query": "q", "result_count": result_count},
            ]
        },
    }


@pytest.mark.parametrize(
    ("kind", "count", "outcome"),
    [("source_error", 3, "degraded"), ("rate_limit", 0, "rate_limited")],
)
def test_a_failed_source_without_a_row_still_counts(
    kind: str, count: int, outcome: str, tmp_path: Path
) -> None:
    session = SessionManager(tmp_path).create("t", "general", "light", ["web"])
    session.query_log.extend(parse_envelope(_web_envelope(kind, count)))

    assert channel_outcomes(session)["web"] == outcome


@pytest.mark.parametrize("year", ["n.d.", "2024-01", None])
def test_a_year_that_is_not_a_number_is_ranked_and_reported(year: object) -> None:
    finding = _finding(metadata={"year": year})

    assert 0.0 <= compute_relevance_score(finding) <= 1.0
    identify_gaps([finding], ["academic"])


def test_a_citation_count_with_a_separator_earns_its_bonus() -> None:
    finding = _finding(metadata={"citations": "1,200"})

    assert compute_relevance_score(finding) == pytest.approx(0.7)


def test_a_result_count_with_a_suffix_is_read() -> None:
    (log,) = parse_envelope(
        {"channel": "web", "queries": [{"query": "q", "result_count": "10+"}]}
    )
    (legacy,) = parse_envelope(
        {"channel": "web", "metadata": {"results_found": "about ten"}}
    )

    assert (log.result_count, legacy.result_count) == (10, 0)


@pytest.mark.parametrize(("given", "stored"), [("0.8", 0.8), ("high", 0.5)])
def test_a_relevance_written_as_text_is_read(given: str, stored: float) -> None:
    assert _finding(relevance=given).relevance == stored


def test_a_missing_year_and_venue_are_not_cited_as_none() -> None:
    citation = format_citation(
        _finding(metadata={"year": None, "venue": None, "authors": None})
    )

    assert "None" not in citation
    assert "n.d." in citation


def test_an_unrelated_repository_scores_below_a_matching_one() -> None:
    topic = "raft consensus library"
    unrelated = parse_github_result(
        {"url": "https://github.com/a/recipe-box", "title": "my cooking recipes"},
        topic,
    )
    matching = parse_github_result(
        {"url": "https://github.com/b/raft", "title": "Raft consensus library"}, topic
    )

    assert unrelated is not None
    assert matching is not None
    assert unrelated.relevance < 0.5 < matching.relevance


@pytest.mark.parametrize(
    ("topic", "matched"),
    [
        ("breakfast planning", "fallback"),
        ("author attribution", "fallback"),
        ("code maintainability", "keyword"),
        ("message queues", "keyword"),
        ("password encryption", "keyword"),
        ("authorization rules", "keyword"),
        ("oauth login flow", "keyword"),
        ("caching layer", "keyword"),
        ("hallucinated output", "keyword"),
    ],
)
def test_catalogue_keywords_match_words(topic: str, matched: str) -> None:
    assert formulate_contradiction(topic, "general")["matched"] == matched


def test_a_paper_saved_as_pdf_is_not_fetched_again(tmp_path: Path) -> None:
    fetches: list[str] = []

    def fetch(url: str, *args: object, **kwargs: object) -> Response:
        fetches.append(url)
        return Response(200, "%PDF-1.4 x", {}, content=b"%PDF-1.4 x")

    with patch("tome.channels.paper.shutil.which", return_value=None):
        first = read_papers(["https://example.org/p.pdf"], folder=tmp_path, fetch=fetch)
        second = read_papers(
            ["https://example.org/p.pdf"], folder=tmp_path, fetch=fetch
        )

    assert first["papers"][0]["status"] == "pdf_saved"
    assert second["papers"][0]["cached"] is True
    assert len(fetches) == 1


def test_the_playbook_completes_the_session_it_saves() -> None:
    step = _read("skills/research-playbook/SKILL.md").split("### Step 6")[1]
    step = step.split("### Step 7")[0]

    assert step.index("session.mark_complete()") < step.index("mgr.save(session)")


def test_dig_does_not_require_an_unfinished_session() -> None:
    for document in ("commands/dig.md", "skills/dig-playbook/SKILL.md"):
        assert not re.search(r"\bactive\b", _read(document), re.I), document


def test_the_readme_domain_examples_classify_as_listed() -> None:
    from tome.scripts.domain_classifier import classify  # noqa: PLC0415 - only this test needs it

    rows = re.findall(
        r'^\| ([a-z-]+) \| [a-z]+ \| "([^"]+)" \|$', _read("README.md"), re.M
    )

    assert len(rows) >= 10
    assert [(domain, classify(topic).domain) for domain, topic in rows] == [
        (domain, domain) for domain, _ in rows
    ]


def test_reddit_is_described_as_the_feed_the_code_reads() -> None:
    for document in ("skills/discourse/SKILL.md", "README.md"):
        text = _read(document)
        assert "JSON API" not in text.split("Reddit")[1][:120], document
        assert ".json" not in text, document


def test_the_cite_command_shows_the_formats_the_code_emits() -> None:
    document = _read("commands/cite.md")
    github = format_citation(
        _finding(source="github", title="o/r", url="URL", metadata={"stars": 5})
    )

    assert github == '"o/r". GitHub, 5 stars. URL'
    assert '"Repo". GitHub, N stars. URL' in document
    assert 'Author, "Repo"' not in document


def test_the_export_snippet_runs_in_an_empty_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    skill = _read("skills/export-playbook/SKILL.md")
    snippet = skill.split("## Workflow")[1].split("```python\n")[1].split("```")[0]
    monkeypatch.chdir(tmp_path)

    exec(snippet, {})  # noqa: S102 - the documentation under test  # nosec B102
    assert "No research session" in capsys.readouterr().out

    session = SessionManager(tmp_path).create("t", "general", "light", ["web"])
    SessionManager(tmp_path).save(session)
    exec(snippet, {})  # noqa: S102 - the documentation under test  # nosec B102

    assert (tmp_path / "docs" / "research" / f"export-{session.id}.md").is_file()


def test_a_completed_session_is_not_announced_and_still_loads(tmp_path: Path) -> None:
    from hooks._session_utils import load_active_session  # noqa: PLC0415 - plugin root

    manager = SessionManager(tmp_path)
    session = manager.create("t", "general", "light", ["web"])
    manager.save(session)
    assert load_active_session(tmp_path / ".tome" / "sessions") is not None

    session.mark_complete()
    manager.save(session)

    latest = manager.load_latest()
    assert load_active_session(tmp_path / ".tome" / "sessions") is None
    assert latest is not None
    assert latest.id == session.id
