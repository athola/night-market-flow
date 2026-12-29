"""Channel agents get their queries and control from a command they can run.

A 2026-12-28 screen ran each agent as deployed. ``code-searcher`` was told
to ``from tome.channels.github import ...`` with no import path, found no
``tome``, and returned an empty envelope with no control recorded.
``web-searcher`` was given the same instruction and has no Bash tool.

Every test here runs against a fake transport. None touches the network.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from tome.channels import canary, http
from tome.channels import fetch as fetch_cli
from tome.channels.web import expand_web_queries
from tome.synthesis.quality import parse_envelope

AGENTS = Path(__file__).parents[2] / "agents"
REPO = {
    "full_name": "o/r",
    "html_url": "https://github.com/o/r",
    "stargazers_count": 9,
    "description": "retry helper",
}
LINUX = json.dumps({"total_count": 1, "items": [{"full_name": "torvalds/linux"}]})
STORY_1 = json.dumps({"hits": [{"title": "Y Combinator", "author": "pg"}]})


def _routed(routes: dict[str, http.Response]):
    def fetch(url: str, **_: object) -> http.Response:
        for needle, reply in routes.items():
            if needle in url:
                return reply
        return http.Response(404, "", {})

    return fetch


def _ok(body: str) -> http.Response:
    return http.Response(200, body, {})


@pytest.mark.parametrize("channel", sorted(canary.CANARY_TARGETS))
def test_control_passes_only_when_the_known_document_came_back(channel: str) -> None:
    target = canary.CANARY_TARGETS[channel]
    host = target.url.split("/")[2]
    passed = fetch_cli.run_control(
        channel, fetch=_routed({host: _ok(f"x {target.marker} y")})
    )
    assert passed["queries"] == [
        {"source": "canary", "query": target.url, "result_count": 1}
    ]
    assert passed["errors"] == []
    empty = fetch_cli.run_control(channel, fetch=_routed({host: _ok("<html></html>")}))
    assert empty["queries"][0]["result_count"] == 0
    assert empty["errors"][0]["kind"] == "source_error"
    assert target.marker in empty["errors"][0]["message"]


@pytest.mark.parametrize("channel", sorted(canary.CANARY_TARGETS))
def test_marker_is_part_of_what_a_maintainer_is_told_to_expect(channel: str) -> None:
    target = canary.CANARY_TARGETS[channel]
    assert target.marker in target.expected


def test_a_rate_limited_control_reads_as_rate_limited() -> None:
    report = fetch_cli.run_control(
        "code", fetch=_routed({"github": http.Response(429, "", {})})
    )
    assert report["errors"][0]["kind"] == "rate_limit"
    assert report["queries"][0]["error"]["kind"] == "rate_limit"


def test_code_search_reports_control_findings_and_remaining_queries() -> None:
    routes = {
        "repo:torvalds": _ok(LINUX),
        "search/repositories": _ok(json.dumps({"items": [REPO]})),
    }
    report = fetch_cli.search_code("retry backoff", fetch=_routed(routes))
    assert [q["source"] for q in report["queries"]] == ["canary", "github_api"]
    assert report["queries"][1]["query"].startswith("https://api.github.com/")
    assert report["findings"][0]["url"] == REPO["html_url"]
    assert all("retry backoff" in q for q in report["websearch"])
    assert [log.channel for log in parse_envelope(report)] == ["code", "code"]


def test_hn_search_reports_control_findings_and_remaining_queries() -> None:
    hit = {"title": "T", "url": "https://e.org/a", "points": 90, "objectID": "7"}
    routes = {
        "tags=story_1": _ok(STORY_1),
        "algolia": _ok(json.dumps({"hits": [hit]})),
    }
    report = fetch_cli.search_hn("retry", fetch=_routed(routes))
    assert [q["source"] for q in report["queries"]] == ["canary", "hn"]
    assert report["findings"][0]["url"] == "https://e.org/a"
    assert any("lobste.rs" in q for q in report["websearch"])
    assert sum("site:" in q for q in report["websearch"]) >= 2


@pytest.mark.parametrize("body", ["not json", "[]"])
def test_an_unreadable_reply_is_an_error_not_an_empty_search(body: str) -> None:
    routes = {"repo:torvalds": _ok(LINUX), "search/repositories": _ok(body)}
    report = fetch_cli.search_code("x", fetch=_routed(routes))
    assert report["errors"][0]["source"] == "github_api"
    assert report["queries"][1]["error"]["kind"] == "source_error"


@pytest.mark.parametrize("argv", [["code", "t"], ["hn", "t"], ["canary", "web"]])
def test_command_line_reaches_each_search(argv, monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        fetch_cli, "_SEARCHES", {argv[0]: lambda args: {"ran": args.command}}
    )
    assert fetch_cli.main(argv) == 0
    assert json.loads(capsys.readouterr().out) == {"ran": argv[0]}


# --- what the agents are told ---------------------------------------------

CHANNEL_AGENTS = [
    "code-searcher.md",
    "discourse-scanner.md",
    "literature-reviewer.md",
    "web-searcher.md",
]


@pytest.mark.parametrize("name", CHANNEL_AGENTS)
def test_agent_is_never_told_to_import_tome(name: str) -> None:
    text = (AGENTS / name).read_text(encoding="utf-8")
    assert not re.search(r"^\s*(from|import) tome", text, re.MULTILINE)


@pytest.mark.parametrize("name", CHANNEL_AGENTS)
def test_agent_runs_tome_only_when_it_has_a_shell(name: str) -> None:
    text = (AGENTS / name).read_text(encoding="utf-8")
    has_shell = re.search(r"^  - Bash$", text, re.MULTILINE) is not None
    commands = re.findall(r"^.*python3 -m tome\.channels\.fetch.*$", text, re.MULTILINE)
    assert bool(commands) == has_shell
    assert all('PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/src"' in line for line in commands)


def test_web_searcher_states_the_control_and_queries_tome_defines() -> None:
    text = (AGENTS / "web-searcher.md").read_text(encoding="utf-8")
    target = canary.CANARY_TARGETS["web"]
    assert target.url in text
    assert target.marker in text
    for query in expand_web_queries("<topic>")[:-1]:
        assert f"`{query}`" in text
    assert "`<topic> <current year>`" in text


# --- GitHub's 403 ----------------------------------------------------------


@pytest.mark.parametrize(
    ("headers", "kind"),
    [
        ({"X-RateLimit-Remaining": "0"}, "rate_limit"),
        ({"x-ratelimit-remaining": "0"}, "rate_limit"),
        ({"Retry-After": "60"}, "rate_limit"),
        ({"X-RateLimit-Remaining": "7"}, "source_error"),
        ({}, "source_error"),
    ],
)
def test_a_403_is_a_rate_limit_only_when_the_server_says_so(headers, kind) -> None:
    """GitHub answers 403 both to a spent search quota and to a refusal."""
    reply = http.Response(403, "", headers)
    report = fetch_cli.run_control("code", fetch=_routed({"github": reply}))
    assert report["errors"][0]["kind"] == kind
    assert "403" in report["errors"][0]["message"]
