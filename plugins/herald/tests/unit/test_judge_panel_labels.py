"""Results are labeled from the roster, whatever an agent calls itself."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "workflows" / "judge-panel.js"

# Runs the workflow body with stub agents that all return one label.
HARNESS = """
const src = require('fs').readFileSync(process.argv[1], 'utf8')
  .replace('export const meta', 'const meta')
const reply = JSON.parse(process.argv[3])
const AsyncFunction = (async () => {}).constructor
const run = new AsyncFunction('args', 'agent', 'parallel', 'log', src)
run(
  JSON.parse(process.argv[2]),
  async () => ({ ...reply }),
  (tasks) => Promise.all(tasks.map((task) => task())),
  () => {},
).then((out) => console.log(JSON.stringify(out)))
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_identical_agent_labels_still_give_distinct_roster_labels() -> None:
    """A repeated or wrong label would misattribute a result."""
    args = {"claim": "done"}
    reply = {"lens": "same", "complete": True, "reason": "r"}
    done = subprocess.run(
        ["node", "-e", HARNESS, str(SCRIPT), json.dumps(args), json.dumps(reply)],
        capture_output=True,
        text=True,
        check=True,
    )

    labels = [item["lens"] for item in json.loads(done.stdout)["verdicts"]]

    assert labels == ["execution", "scope", "regression"]
