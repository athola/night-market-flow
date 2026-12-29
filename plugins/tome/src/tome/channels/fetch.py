"""Fetch a channel's sources directly, for agents whose WebFetch falls short.

WebFetch cannot retry a 429, send an API key, or reach reddit.com. On
2026-10-05 that left a research run with no academic results, since arXiv
and Semantic Scholar both answered 429, and no Reddit results. The
channel agents run this module through Bash instead::

    python -m tome.channels.fetch academic "wifi halow mesh throughput"
    python -m tome.channels.fetch code "retry backoff"
    python -m tome.channels.fetch hn "retry backoff"
    python -m tome.channels.fetch reddit "meshtastic speed" -s amateurradio
    python -m tome.channels.fetch canary academic
    python -m tome.channels.fetch fulltext --doi 10.1145/3570361.3613268
    python -m tome.channels.fetch paper 2610.09239 10.1145/3570361.3613268

``paper`` saves the text of each named paper and says where (see ``paper``).
Each of the others prints the channel JSON the agents return: findings, one ``queries``
row per source with its result count, and ``errors`` naming each source
that was rate-limited or blocked. A rate-limited source then reads as
rate-limited, not as an empty field.

``code`` and ``hn`` run the channel's positive control first, so an agent
cannot leave it out, and list under ``websearch`` the queries only the
agent's own WebSearch tool can run. ``canary`` runs a control alone.

The parsers stay pure in ``academic`` and ``discourse``. This module is
the only one that touches the network.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Callable, Sequence
from typing import Any

from tome.channels import academic, canary, discourse, github, http, paper

Fetch = Callable[..., http.Response]
Parser = Callable[[str], list]

# Reddit answered a second rapid feed request with 429 (probed 2026-10-05).
REDDIT_SPACING_SECONDS = 2.0

# Agents run this through Bash, which stops a command at 120s by default
# and loses everything it would have printed. One request already in
# flight can run 30s past the budget, so the budget ends at 90s. A source
# not started by then is reported as skipped.
BUDGET_SECONDS = 90.0
_BUDGET_SPENT = "skipped, time budget spent"


# json.JSONDecodeError is a ValueError. KeyError, TypeError and
# AttributeError cover a well-formed body that is not the shape the
# service documents: `.get` on a list or on None raises the last.
_UNPARSEABLE = (ValueError, KeyError, TypeError, AttributeError)


def _is_rate_limited(reply: http.Response) -> bool:
    """Tell a spent quota from a refusal.

    GitHub answers 403 to both, and marks the quota with a zero
    ``X-RateLimit-Remaining`` or a ``Retry-After``.
    """
    if reply.status == http.TOO_MANY_REQUESTS:
        return True
    headers = {name.lower(): value for name, value in reply.headers.items()}
    return reply.status == http.FORBIDDEN and (
        headers.get("x-ratelimit-remaining") == "0" or "retry-after" in headers
    )


def _error(source: str, reply: http.Response) -> dict[str, str]:
    if _is_rate_limited(reply):
        message = f"HTTP {reply.status}"
        return {"kind": "rate_limit", "source": source, "message": message}
    reason = reply.error or f"HTTP {reply.status}"
    return {"kind": "source_error", "source": source, "message": reason}


def _s2_headers() -> dict[str, str]:
    """Semantic Scholar's shared anonymous pool is what returned 429."""
    key = os.environ.get("SEMANTIC_SCHOLAR_API_KEY")
    return {"x-api-key": key} if key else {}


def _spent(source: str) -> dict[str, str]:
    return {"kind": "source_error", "source": source, "message": _BUDGET_SPENT}


def _query_row(
    source: str, query: str, result_count: int, error: dict[str, str] | None
) -> dict[str, Any]:
    """One query, carrying its own failure.

    Agents copy these rows into their envelope as printed, and
    ``parse_envelope`` reads a query's error from its row. A failure
    recorded only in the channel's ``errors`` list made a rate-limited
    source read as a successful empty search.
    """
    row: dict[str, Any] = {
        "source": source,
        "query": query,
        "result_count": result_count,
    }
    if error is not None:
        row["error"] = {"kind": error["kind"], "message": error["message"]}
    return row


def _channel_report(
    channel: str,
    findings: list[dict[str, Any]],
    queries: list[dict[str, Any]],
    errors: list[dict[str, str]],
) -> dict[str, Any]:
    """The report shape every channel search returns."""
    return {
        "channel": channel,
        "findings": findings,
        "queries": queries,
        "errors": errors,
    }


def search_academic(
    topic: str,
    *,
    fetch: Fetch = http.fetch,
    limit: int = 10,
    budget_seconds: float = BUDGET_SECONDS,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Search arXiv, Semantic Scholar and OpenAlex and report each source."""
    deadline = clock() + budget_seconds
    sources: list[tuple[str, str, dict[str, str], Parser]] = [
        (
            "arxiv",
            academic.build_arxiv_search_url(topic, limit),
            {},
            academic.parse_arxiv_response,
        ),
        (
            "semantic_scholar",
            academic.build_semantic_scholar_url(topic, limit),
            _s2_headers(),
            lambda body: academic.parse_semantic_scholar_response(json.loads(body)),
        ),
        (
            "openalex",
            academic.build_openalex_search_url(topic, limit),
            {},
            lambda body: academic.parse_openalex_response(json.loads(body)),
        ),
    ]
    findings: list[dict[str, Any]] = []
    queries: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for source, url, headers, parse in sources:
        found: list[dict[str, Any]] = []
        failure = None
        if clock() >= deadline:
            failure = _spent(source)
            errors.append(failure)
            queries.append(_query_row(source, topic, 0, failure))
            continue
        reply = fetch(url, headers=headers, deadline=deadline)
        if reply.status != http.OK:
            failure = _error(source, reply)
        else:
            try:
                found = [f.to_dict() for f in parse(reply.body)]
            except _UNPARSEABLE:
                failure = {
                    "kind": "source_error",
                    "source": source,
                    "message": "unparseable response",
                }
        if failure:
            errors.append(failure)
        findings.extend(found)
        queries.append(_query_row(source, topic, len(found), failure))
    return _channel_report("academic", findings, queries, errors)


def _openalex_candidates(body: str) -> list[dict[str, str]]:
    """PDF locations, repository copies first: publishers block bots (ACM 403)."""
    locations = json.loads(body).get("locations") or []
    ranked = sorted(
        (loc for loc in locations if loc.get("pdf_url")),
        key=lambda loc: (loc.get("source") or {}).get("type") != "repository",
    )
    return [{"url": loc["pdf_url"], "source": "openalex"} for loc in ranked]


def _arxiv_candidates(body: str) -> list[dict[str, str]]:
    return [
        {"url": f.metadata["pdf_url"], "source": "arxiv"}
        for f in academic.parse_arxiv_response(body)
        if f.metadata.get("pdf_url")
    ]


def _s2_candidates(body: str) -> list[dict[str, str]]:
    pdf = (json.loads(body).get("openAccessPdf") or {}).get("url")
    return [{"url": pdf, "source": "semantic_scholar"}] if pdf else []


def _unpaywall_candidates(body: str) -> list[dict[str, str]]:
    best = academic.parse_unpaywall_response(json.loads(body))
    return [{"url": best, "source": "unpaywall"}] if best else []


def find_full_text(
    *,
    doi: str | None = None,
    title: str | None = None,
    fetch: Fetch = http.fetch,
    budget_seconds: float = BUDGET_SECONDS,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Collect open-access copies of one paper, recording every source tried."""
    deadline = clock() + budget_seconds
    lookups: list[tuple[str, str, dict[str, str], Parser]] = []
    tried: list[dict[str, Any]] = []
    if doi:
        lookups.append(
            ("openalex", academic.build_openalex_doi_url(doi), {}, _openalex_candidates)
        )
    if title:
        lookups.append(
            ("arxiv", academic.build_arxiv_title_url(title), {}, _arxiv_candidates)
        )
    if doi:
        lookups.append(
            (
                "semantic_scholar",
                academic.build_semantic_scholar_doi_url(doi),
                _s2_headers(),
                _s2_candidates,
            )
        )
        try:
            lookups.append(
                (
                    "unpaywall",
                    academic.build_unpaywall_url(doi),
                    {},
                    _unpaywall_candidates,
                )
            )
        except ValueError:
            tried.append(
                {"source": "unpaywall", "status": "skipped: TOME_CONTACT_EMAIL unset"}
            )

    candidates: list[dict[str, str]] = []
    for source, url, headers, extract in lookups:
        if clock() >= deadline:
            tried.append({"source": source, "status": _BUDGET_SPENT})
            continue
        reply = fetch(url, headers=headers, deadline=deadline)
        tried.append({"source": source, "status": reply.status})
        if reply.status == http.OK:
            try:
                candidates.extend(extract(reply.body))
            except _UNPARSEABLE:
                tried[-1]["status"] = "unparseable response"

    unique: list[dict[str, str]] = []
    seen: set[str] = set()
    for candidate in candidates:
        if candidate["url"] not in seen:
            seen.add(candidate["url"])
            unique.append(candidate)
    return {"doi": doi, "title": title, "candidates": unique, "tried": tried}


def run_control(channel: str, *, fetch: Fetch = http.fetch) -> dict[str, Any]:
    """Fetch the channel's known document and report whether it came back."""
    target = canary.CANARY_TARGETS[channel]
    reply = fetch(target.url)
    failure = None
    if reply.status != http.OK:
        failure = _error("canary", reply)
    elif target.marker not in reply.body:
        failure = {
            "kind": "source_error",
            "source": "canary",
            "message": f"reply does not contain {target.marker!r}",
        }
    row = _query_row("canary", target.url, 0 if failure else 1, failure)
    return _channel_report(channel, [], [row], [failure] if failure else [])


def _search_after_control(
    channel: str, source: str, url: str, parse: Parser, *, fetch: Fetch
) -> dict[str, Any]:
    """Run the control, then one JSON search, and report both."""
    report = run_control(channel, fetch=fetch)
    reply = fetch(url)
    found: list[dict[str, Any]] = []
    failure = None
    if reply.status != http.OK:
        failure = _error(source, reply)
    else:
        try:
            found = [f.to_dict() for f in parse(reply.body)]
        except _UNPARSEABLE:
            failure = {
                "kind": "source_error",
                "source": source,
                "message": "unparseable response",
            }
    if failure:
        report["errors"].append(failure)
    report["findings"] = found
    report["queries"].append(_query_row(source, url, len(found), failure))
    return report


def search_code(topic: str, *, fetch: Fetch = http.fetch) -> dict[str, Any]:
    """Search GitHub repositories and list the WebSearch queries left to run."""
    report = _search_after_control(
        "code",
        "github_api",
        github.build_github_api_search(topic),
        lambda body: github.rank_github_findings(
            github.parse_github_api_response(json.loads(body), topic)
        ),
        fetch=fetch,
    )
    report["websearch"] = github.build_github_search_queries(topic)
    return report


def search_hn(topic: str, *, fetch: Fetch = http.fetch) -> dict[str, Any]:
    """Search Hacker News and list the WebSearch queries left to run."""
    report = _search_after_control(
        "discourse",
        "hn",
        discourse.build_hn_search_url(topic),
        lambda body: discourse.parse_hn_response(json.loads(body)),
        fetch=fetch,
    )
    report["websearch"] = [
        discourse.build_lobsters_websearch_query(topic),
        *discourse.build_blog_search_queries(topic),
    ]
    return report


def search_reddit(  # noqa: PLR0913 - four keyword-only seams (fetch, sleep, budget, clock) the tests inject
    topic: str,
    subreddits: Sequence[str],
    *,
    fetch: Fetch = http.fetch,
    sleep: Callable[[float], None] = time.sleep,
    budget_seconds: float = BUDGET_SECONDS,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Search each subreddit's Atom feed, spacing the requests."""
    deadline = clock() + budget_seconds
    findings: list[dict[str, Any]] = []
    queries: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for index, subreddit in enumerate(subreddits):
        found = []
        # Budget first: spacing before a subreddit that is then skipped spends
        # the time the budget exists to save.
        if clock() >= deadline:
            error = _spent("reddit")
            error["message"] = f"r/{subreddit}: {_BUDGET_SPENT}"
            errors.append(error)
            queries.append(_query_row("reddit", f"r/{subreddit} {topic}", 0, error))
            continue
        if index:
            sleep(REDDIT_SPACING_SECONDS)
        reply = fetch(
            discourse.build_reddit_rss_search_url(topic, subreddit), deadline=deadline
        )
        failure = None
        if reply.status == http.OK:
            found = [
                f.to_dict() for f in discourse.parse_reddit_rss(reply.body, subreddit)
            ]
        else:
            failure = _error("reddit", reply)
            failure["message"] = f"r/{subreddit}: {failure['message']}"
            errors.append(failure)
        findings.extend(found)
        queries.append(
            _query_row("reddit", f"r/{subreddit} {topic}", len(found), failure)
        )
    return _channel_report("discourse", findings, queries, errors)


_SEARCHES: dict[str, Callable[[argparse.Namespace], dict[str, Any]]] = {
    "academic": lambda args: search_academic(args.topic),
    "canary": lambda args: run_control(args.channel),
    "code": lambda args: search_code(args.topic),
    "hn": lambda args: search_hn(args.topic),
    "reddit": lambda args: search_reddit(args.topic, args.subreddit or ["programming"]),
    "fulltext": lambda args: find_full_text(doi=args.doi, title=args.title),
    "paper": lambda args: paper.read_papers(
        args.name, refresh=args.refresh, pdf=args.pdf
    ),
}


def main(argv: Sequence[str] | None = None) -> int:
    """Run one search and print its JSON report."""
    parser = argparse.ArgumentParser(prog="python -m tome.channels.fetch")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("academic").add_argument("topic")
    sub.add_parser("code").add_argument("topic")
    sub.add_parser("hn").add_argument("topic")
    control = sub.add_parser("canary", help="run a channel's positive control")
    control.add_argument("channel", choices=sorted(canary.CANARY_TARGETS))
    reddit = sub.add_parser("reddit")
    reddit.add_argument("topic")
    reddit.add_argument("-s", "--subreddit", action="append")
    fulltext = sub.add_parser("fulltext")
    fulltext.add_argument("--doi")
    fulltext.add_argument("--title")
    read = sub.add_parser("paper", help="save the full text of named papers")
    read.add_argument("name", nargs="+", help="arXiv ID, PMC ID, DOI, address or title")
    read.add_argument("--refresh", action="store_true", help="fetch it again")
    read.add_argument("--pdf", action="store_true", help="arXiv: read the PDF")
    args = parser.parse_args(argv)
    if args.command == "fulltext" and not (args.doi or args.title):
        parser.error("fulltext needs --doi or --title")
    json.dump(_SEARCHES[args.command](args), sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
