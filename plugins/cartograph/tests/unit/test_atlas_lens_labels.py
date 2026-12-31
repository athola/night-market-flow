"""The atlas workflow labels each diagram with the lens it asked for."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ATLAS = Path(__file__).resolve().parents[2] / "workflows" / "atlas.js"
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_an_agent_cannot_relabel_its_lens(tmp_path: Path) -> None:
    program = (
        "const log = () => {};\nconst phase = () => {};\n"
        "const parallel = (t) => Promise.all(t.map((f) => f()));\n"
        "const args = { root: '.' };\n"
        "const agent = async (prompt, opts) => opts.label === 'reconcile'"
        " ? { disagreements: [] }"
        " : { lens: 'same', mermaid: 'graph TD', nodes: ['a'] };\n"
        "(async () => {\n"
        + ATLAS.read_text().replace("export const meta", "const meta", 1)
        + "\n})().then((r) => console.log(JSON.stringify(r)));\n"
    )
    path = tmp_path / "atlas.mjs"
    path.write_text(program)
    run = subprocess.run(
        [NODE, str(path)], capture_output=True, text=True, timeout=60, check=True
    )

    lenses = [d["lens"] for d in json.loads(run.stdout)["diagrams"]]

    assert "same" not in lenses
    assert len(set(lenses)) == len(lenses) > 1
