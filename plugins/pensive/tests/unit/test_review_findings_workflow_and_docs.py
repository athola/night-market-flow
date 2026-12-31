"""Shipped shell blocks, the parity workflow and make targets, run for real."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[2]
MODULES = PLUGIN / "skills"
NODE = shutil.which("node")


def _bash_block(relative: str, containing: str) -> str:
    text = (MODULES / relative).read_text()
    blocks = re.findall(r"```bash\n(.*?)```", text, re.DOTALL)
    return next(block for block in blocks if containing in block)


def _bash(script: str, cwd: Path, env: dict[str, str] | None = None) -> str:
    return subprocess.run(
        ["bash", "-c", script],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
        env=env,
    ).stdout


def test_criterion_block_sends_its_rows_to_kuva(tmp_path: Path) -> None:
    stub = tmp_path / "kuva"
    stub.write_text("#!/bin/sh\ncat > received\n")
    stub.chmod(0o755)
    estimates = tmp_path / "target" / "criterion" / "parse" / "new"
    estimates.mkdir(parents=True)
    (estimates / "estimates.json").write_text('{"mean": {"point_estimate": 5}}')
    block = _bash_block(
        "performance-review-playbook/modules/kuva-visualization.md", "criterion"
    )

    _bash(block, tmp_path, {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"})

    assert "parse\tafter\t5.0" in (tmp_path / "received").read_text()


def test_scattered_concept_counts_name_prefixes(tmp_path: Path) -> None:
    for name in ("one", "two", "three", "four", "five"):
        (tmp_path / f"{name}.py").write_text(f"\n\ndef load_{name}():\n    pass\n")
    block = _bash_block(
        "code-refinement/modules/architectural-fit.md", "SCATTERED_CONCEPT"
    )

    assert _bash(block, tmp_path).split() == [
        "SCATTERED_CONCEPT",
        "(5",
        "files):",
        "load",
    ]


def test_every_marker_selection_target_selects_a_test() -> None:
    markers = re.findall(
        r"pytest_selection,-v -m (\w+)", (PLUGIN / "Makefile").read_text()
    )
    tests = "".join(p.read_text() for p in (PLUGIN / "tests").rglob("test_*.py"))

    for marker in markers:
        assert f"mark.{marker}\n" in tests, marker


_SHIM = """
const __log = [];
const log = (m) => __log.push(m);
const phase = () => {};
const parallel = (thunks) => Promise.all(thunks.map((t) => t()));
"""


def _sweep(agent_js: str, platforms: list[dict], tmp_path: Path) -> dict:
    body = (PLUGIN / "workflows" / "parity-sweep.js").read_text()
    program = (
        _SHIM
        + f"const args = {json.dumps({'platforms': platforms})};\n"
        + "const prompts = [];\n"
        + f"const agent = async (prompt, opts) => {{ prompts.push(prompt); {agent_js} }};\n"
        + "(async () => {\n"
        + body.replace("export const meta", "const meta", 1)
        + "\n})().then((result) => console.log(JSON.stringify({ result, prompts })));\n"
    )
    path = tmp_path / "sweep.mjs"
    path.write_text(program)
    run = subprocess.run(
        [NODE, str(path)], capture_output=True, text=True, timeout=60, check=True
    )
    return json.loads(run.stdout)


_PLATFORMS = [{"name": "ios", "root": "apps/ios"}, {"name": "droid", "root": "apps/a"}]

_INVENTORY = (
    "if (opts.label.startsWith('inventory:'))"
    " return { platform: 'some client', features: [] };"
)


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_a_dead_align_agent_is_a_failure_not_parity(tmp_path: Path) -> None:
    out = _sweep(_INVENTORY + "return null;", _PLATFORMS, tmp_path)

    assert out["result"]["failed"] == "align"
    assert "confirmed" not in out["result"]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_verifiers_see_every_platform_whatever_it_called_itself(
    tmp_path: Path,
) -> None:
    agent_js = _INVENTORY + (
        "if (opts.label === 'align') return { mismatches:"
        " [{ feature: 'x', kind: 'missing', detail: 'd' }] };"
        "return { feature: 'x', confirmed: true, evidence: 'f:1' };"
    )

    out = _sweep(agent_js, _PLATFORMS, tmp_path)

    assert "ios at apps/ios, droid at apps/a" in out["prompts"][-1]
    assert "some client" not in out["prompts"][-2]


def test_module_commands_stop_when_the_plugin_root_is_unset() -> None:
    bare = [
        f"{path.relative_to(PLUGIN)}:{number}"
        for path in MODULES.glob("*/modules/*.md")
        for number, line in enumerate(path.read_text().splitlines(), 1)
        if '"${CLAUDE_PLUGIN_ROOT}/' in line
    ]

    assert bare == []


@pytest.mark.parametrize("name", ["cleanup", "discovery-prefilter"])
def test_docs_do_not_name_removed_commands(name: str) -> None:
    named = [
        str(path.relative_to(PLUGIN))
        for path in PLUGIN.glob("[acs]*/**/*.md")
        if f"`/{name}`" in path.read_text()
    ]

    assert named == []


def test_the_tier_flag_is_not_offered_where_nothing_reads_it() -> None:
    for relative in (
        "commands/performance-review.md",
        "skills/performance-review-playbook/SKILL.md",
    ):
        assert "--tier" not in (PLUGIN / relative).read_text(), relative


def test_documented_graph_builds_can_run_leiden() -> None:
    for path in PLUGIN.glob("[cs]*/**/*.md"):
        for block in re.findall(r"```bash\n(.*?)```", path.read_text(), re.DOTALL):
            if "scripts/graph_build.py" in block:
                assert "igraph" in block, path.relative_to(PLUGIN)


def test_the_fork_example_uses_flags_the_cli_accepts() -> None:
    assert '--session-id "' not in (PLUGIN / "README.md").read_text()
