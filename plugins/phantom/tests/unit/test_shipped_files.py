"""The workflow and container image that ship beside the package."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[2]
NODE = shutil.which("node") or ""

_HARNESS = r"""
const fs = require('fs')
const src = fs.readFileSync(process.argv[2], 'utf8').replace('export const meta', 'const meta')
const agent = async () => ({ surface: 'desktop', working: true, evidence: 'seen' })
const parallel = async (fns) => Promise.all(fns.map((f) => f()))
const run = new Function('args', 'agent', 'parallel', 'phase', 'log',
  `return (async () => {${src}})()`)
run({}, agent, parallel, () => {}, () => {}).then((out) => console.log(JSON.stringify(out)))
"""


@pytest.mark.skipif(not NODE, reason="node is not installed")
def test_each_verdict_carries_the_surface_it_was_asked_about(tmp_path: Path) -> None:
    """An agent's own word for its surface may repeat or differ."""
    harness = tmp_path / "harness.cjs"
    harness.write_text(_HARNESS)
    result = subprocess.run(
        [NODE, str(harness), str(PLUGIN / "workflows" / "surface-check.js")],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )

    verdicts = json.loads(result.stdout)["verdicts"]

    assert [v["surface"] for v in verdicts] == [
        "screenshot",
        "pointer",
        "keyboard",
        "windows",
    ]


def test_the_image_takes_firefox_from_mozilla_and_exposes_no_port() -> None:
    """The Ubuntu `firefox` package is a snap stub, and no VNC server runs."""
    dockerfile = (PLUGIN / "scripts" / "Dockerfile").read_text()

    assert "packages.mozilla.org/apt" in dockerfile
    assert "Pin-Priority: 1000" in dockerfile
    assert "EXPOSE" not in dockerfile
