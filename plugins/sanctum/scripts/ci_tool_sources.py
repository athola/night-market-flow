"""Everything the CI scan asks the network: run history, registries, new tools.

Each function takes the fetcher it uses, so tests never leave the machine.
Only names that match a strict pattern, numbers and dates are kept from a
reply. Descriptions are written by strangers and are dropped here.
"""

from __future__ import annotations

import json
import re
import statistics
import subprocess  # nosec B404 - runs gh with a fixed argument list
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from http import HTTPStatus
from pathlib import Path
from typing import Any

Fetch = Callable[[str], Any]

REGISTRIES = {
    "crates": "https://crates.io/api/v1/crates/{}",
    "pypi": "https://pypi.org/pypi/{}/json",
    "npm": "https://registry.npmjs.org/{}/latest",
    "github": "https://api.github.com/repos/{}/releases/latest",
}
_VERSION_AT = {
    "crates": ("crate", "max_stable_version"),
    "pypi": ("info", "version"),
    "npm": ("version",),
    "github": ("tag_name",),
}
_SAFE_NAME = re.compile(r"[A-Za-z0-9][\w.-]{0,63}(/[A-Za-z0-9][\w.-]{0,99})?")
_SAFE_VERSION = re.compile(r"[\w.+-]{1,40}")
_FAILED = {"failure", "timed_out", "startup_failure"}

STREAK = 3
SLOW_MINUTES = 20
NEAR_LIMIT_MINUTES = 330
#: GitHub stops a hosted job at 6 hours. Far longer means a late status edit.
ABSURD_MINUTES = 72 * 60
MIN_DOWNLOADS = 10_000
CRATE_CATEGORIES = (
    "development-tools::cargo-plugins",
    "development-tools::testing",
)
GITHUB_TOPICS = (
    "static-analysis",
    "linter",
    "code-quality",
    "sast",
    "supply-chain-security",
    "testing-tools",
)


class NotFound(Exception):
    """The registry answered, and it has no such package."""


class Unavailable(Exception):
    """The source could not be asked: no gh, no login, or no network."""


def fetch_json(url: str) -> Any:
    """GET a registry URL. Raises NotFound on 404 and OSError otherwise."""
    if not url.startswith("https://"):
        raise ValueError(f"not an https URL: {url}")
    request = urllib.request.Request(  # noqa: S310 - scheme checked above
        url, headers={"User-Agent": "ci-tool-audit"}
    )
    try:
        with urllib.request.urlopen(  # noqa: S310 - scheme checked above  # nosec B310
            request, timeout=20
        ) as reply:
            return json.load(reply)
    except urllib.error.HTTPError as error:
        if error.code == HTTPStatus.NOT_FOUND:
            raise NotFound(url) from error
        raise


def gh_json(root: Path, path: str) -> Any:
    """Call the GitHub API as the logged-in user, from inside the project."""
    try:
        reply = subprocess.run(  # noqa: S603 - fixed program  # nosec B603 B607
            ["gh", "api", "-X", "GET", path],  # noqa: S607 - gh from PATH
            cwd=root,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Unavailable(f"gh could not run ({type(error).__name__})") from error
    if reply.returncode != 0:
        raise Unavailable(f"gh api refused {path.split('?', maxsplit=1)[0]}")
    return json.loads(reply.stdout)


# -- run history --------------------------------------------------------------


def _minutes(run: dict[str, Any]) -> float:
    start, end = (
        datetime.strptime(run[key], "%Y-%m-%dT%H:%M:%SZ")
        for key in ("run_started_at", "updated_at")
    )
    return (end - start).total_seconds() / 60


def judge_runs(workflow: str, runs: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Judge one workflow's completed runs, newest first."""
    found = []

    def add(kind: str, detail: str) -> None:
        found.append({"workflow": workflow, "kind": kind, "detail": detail})

    # A cancelled push or PR run was superseded. A cancelled schedule was stopped.
    judged = [
        run
        for run in runs
        if not run["event"].startswith("pull_request")
        and (run["conclusion"] != "cancelled" or run["event"] == "schedule")
    ]
    streak = 0
    for run in judged:
        if run["conclusion"] not in _FAILED | {"cancelled"}:
            break
        streak += 1
    if streak >= STREAK:
        add("always-fails", f"the last {streak} runs outside pull requests all failed")
    times = [(run["conclusion"], _minutes(run)) for run in runs]
    longest = max((m for _, m in times if m <= ABSURD_MINUTES), default=0)
    if longest >= NEAR_LIMIT_MINUTES:
        add("near-time-limit", f"one run took {longest:.0f} of the 360 min allowed")
    passed = [m for result, m in times if result == "success" and m <= ABSURD_MINUTES]
    if len(passed) >= STREAK and statistics.median(passed) >= SLOW_MINUTES:
        add("slow", f"a passing run takes {statistics.median(passed):.0f} min (median)")
    return found


def history(root: Path) -> list[dict[str, str]]:
    """Judge the recent runs of every active workflow in the project."""
    base = "repos/{owner}/{repo}/actions/workflows"
    flows = [
        flow
        for flow in gh_json(root, f"{base}?per_page=100")["workflows"]
        if flow["state"] == "active" and flow["path"].startswith(".github/")
    ]

    def judge(flow: dict[str, Any]) -> list[dict[str, str]]:
        query = f"{base}/{int(flow['id'])}/runs?status=completed&per_page=20"
        runs = gh_json(root, query)["workflow_runs"]
        return judge_runs(Path(flow["path"]).name, runs)

    with ThreadPoolExecutor(max_workers=4) as pool:
        return [finding for found in pool.map(judge, flows) for finding in found]


# -- registries ---------------------------------------------------------------


def verify(
    tools: Iterable[dict[str, Any]], fetch: Fetch = fetch_json
) -> dict[str, str]:
    """Return each tool's newest version, or `missing`, or `unknown`."""
    result = {}
    for tool in tools:
        registry = tool["registry"]
        url = REGISTRIES[registry].format(tool.get("package", tool["name"]))
        try:
            reply = fetch(url)
            for key in _VERSION_AT[registry]:
                reply = reply[key]
            version = str(reply)
        except NotFound:
            version = "missing"
        except (OSError, ValueError, KeyError, TypeError):
            version = "unknown"
        result[tool["name"]] = version if _SAFE_VERSION.fullmatch(version) else "?"
        if registry == "crates" and fetch is fetch_json:
            time.sleep(1)  # crates.io allows one request a second
    return result


def discover_crates(
    known: set[str], fetch: Fetch = fetch_json, today: date | None = None
) -> list[dict[str, Any]]:
    """List well-used, maintained CI crates that the catalog does not hold."""
    since = ((today or date.today()) - timedelta(days=365)).isoformat()
    found: dict[str, dict[str, Any]] = {}
    for category in CRATE_CATEGORIES:
        query = urllib.parse.urlencode(
            {"category": category, "sort": "recent-downloads", "per_page": 100}
        )
        for crate in fetch(f"https://crates.io/api/v1/crates?{query}")["crates"]:
            name, uses = crate["id"], int(crate["recent_downloads"] or 0)
            is_tool = category == CRATE_CATEGORIES[0] or name.startswith("cargo-")
            if (
                is_tool
                and name not in known
                and _SAFE_NAME.fullmatch(name)
                and uses >= MIN_DOWNLOADS
                and crate["updated_at"] >= since
            ):
                found[name] = {"name": name, "registry": "crates", "uses": uses}
    return sorted(found.values(), key=lambda c: -c["uses"])


def discover_repositories(
    language: str, known: set[str], ask: Fetch, today: date | None = None
) -> list[dict[str, Any]]:
    """List checking tools GitHub users starred that are under two years old.

    PyPI and npm have no search by purpose, so topics on GitHub stand in. One
    topic is a loose label, so a repository has to carry two of them.
    """
    now = today or date.today()
    born = (now - timedelta(days=730)).isoformat()
    alive = (now - timedelta(days=90)).isoformat()
    found: dict[str, dict[str, Any]] = {}
    topics: Counter[str] = Counter()
    for topic in GITHUB_TOPICS:
        query = (
            f"topic:{topic} language:{language} stars:>300 "
            f"created:>{born} pushed:>{alive} archived:false"
        )
        params = urllib.parse.urlencode({"q": query, "sort": "stars", "per_page": 50})
        for repo in ask(f"search/repositories?{params}")["items"]:
            name = repo["full_name"]
            short = name.split("/")[-1].lower()
            if (
                {short, name} & known
                or "awesome" in short
                or not _SAFE_NAME.fullmatch(name)
            ):
                continue
            topics[name] += 1
            stars = int(repo["stargazers_count"])
            found[name] = {"name": name, "registry": "github", "uses": stars}
    kept = [repo for name, repo in found.items() if topics[name] > 1]
    return sorted(kept, key=lambda r: -r["uses"])
