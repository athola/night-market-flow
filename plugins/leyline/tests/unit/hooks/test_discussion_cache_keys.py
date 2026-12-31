"""What the discussion cache stores is what a cold run showed."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).parents[3] / "hooks" / "fetch-recent-discussions.sh"

_FAKE_GH = """#!{python}
import json, re, sys

query = sys.argv[-1]
by_id = {{"DIC_insights": (1, "An insight"), "DIC_learnings": (2, "A learning")}}


def node(number, title):
    day = "2026-10-0%dT00:00:00Z" % number
    return {{"number": number, "title": title, "createdAt": day, "body": "b"}}


if "recent:" in query:
    repository = {{
        "hasDiscussionsEnabled": True,
        "discussionCategories": {{"nodes": [
            {{"id": "DIC_insights", "slug": "insights"}},
            {{"id": "DIC_learnings", "slug": "learnings"}},
        ]}},
        "recent": {{"nodes": [
            dict(node(2, "A learning"), category={{"slug": "learnings"}}),
            dict(node(1, "An insight"), category={{"slug": "insights"}}),
        ]}},
    }}
else:
    repository = {{
        alias: {{"nodes": [node(*by_id[category])]}}
        for alias, category in re.findall(
            r'(\\w+): discussions\\([^)]*categoryId: "(\\w+)"', query
        )
    }}
print(json.dumps({{"data": {{"repository": repository}}}}))
"""


def _run(tmp_path: Path, remote: str) -> str:
    gh = tmp_path / "bin" / "gh"
    gh.parent.mkdir(exist_ok=True)
    gh.write_text(_FAKE_GH.format(python=sys.executable))
    gh.chmod(0o755)
    checkout = tmp_path / "checkout"
    if not checkout.exists():
        checkout.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=checkout, check=True)
        subprocess.run(
            ["git", "remote", "add", "origin", remote], cwd=checkout, check=True
        )
    env = {
        "HOME": str(tmp_path),
        "PATH": f"{gh.parent}{os.pathsep}{os.environ['PATH']}",
        "LEYLINE_CACHE_DIR": str(tmp_path / "cache"),
        "CLAUDE_PLUGIN_OPTION_DISCUSSIONS_CONTEXT": "true",
    }
    done = subprocess.run(
        ["bash", str(HOOK)],
        cwd=checkout,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def test_a_warm_run_shows_what_the_cold_run_showed(tmp_path: Path) -> None:
    remote = "git@github.com:o/r.git"
    cold = _run(tmp_path, remote)
    (tmp_path / "cache" / "discussions-o__r.json").unlink()

    warm = _run(tmp_path, remote)

    assert "#1 An insight" in cold and "#2 A learning" in cold
    assert warm == cold


@pytest.mark.parametrize(
    "remote",
    [
        "ssh://git@ssh.github.com:443/o/r.git",
        "https://github.com/o/r.git",
        "git@github.com:o/r.git",
    ],
)
def test_the_cache_is_keyed_by_owner_and_repository(
    tmp_path: Path, remote: str
) -> None:
    _run(tmp_path, remote)

    assert (tmp_path / "cache" / "discussions-o__r.json").is_file()
