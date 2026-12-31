"""capture-set reports each result under the flow that was asked for."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

WORKFLOW = Path(__file__).resolve().parents[1] / "workflows" / "capture-set.js"

# The runtime's globals, stubbed: every agent answers with the same flow name.
HARNESS = """
const fs = require('fs')
const source = fs.readFileSync(process.argv[1], 'utf8').replace('export const meta', 'const meta')
const prompts = []
const agent = async (prompt) => {
  prompts.push(prompt)
  return { flow: 'same', captured: false, failure: 'boom' }
}
const parallel = (jobs) => Promise.all(jobs.map((job) => job()))
const AsyncFunction = Object.getPrototypeOf(async () => {}).constructor
const run = new AsyncFunction('args', 'agent', 'parallel', 'log', source)
run({ flows: [{ name: 'one' }, { kind: 'browser' }] }, agent, parallel, () => {})
  .then((result) => console.log(JSON.stringify({ result, prompts })))
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_labels_and_skills_come_from_the_roster() -> None:
    run = subprocess.run(
        ["node", "-e", HARNESS, str(WORKFLOW)],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    out = json.loads(run.stdout)

    assert [r["flow"] for r in out["result"]["failed"]] == ["one", "flow-2"]
    assert "Skill(scry:vhs-recording)" in out["prompts"][0]
    assert "session-replay" not in out["prompts"][0]
