"""Every command that runs a script has a target that runs that script.

/make-dogfood reported full coverage while many demos were ``@echo``
lines. This runs its analyzer over the real plugins, so a new command, a
renamed script or a text-only demo fails here.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins" / "abstract" / "scripts"))

from dogfooder import MakefileAnalyzer, MakefileDogfooder  # noqa: E402 - path set above

FINDINGS = {
    finding["plugin"]: finding
    for finding in MakefileDogfooder(root_dir=ROOT).analyze_all()["findings"]
}


def test_the_analyzer_reads_the_plugins() -> None:
    assert len(FINDINGS) > 20
    assert sum(len(f["command_scripts"]) for f in FINDINGS.values()) > 30


@pytest.mark.parametrize("plugin", FINDINGS)
@pytest.mark.parametrize(
    "gap", ["missing_targets", "text_only_targets", "false_live_targets"]
)
def test_no_gap(plugin: str, gap: str) -> None:
    assert FINDINGS[plugin][gap] == []


def test_each_exemption_names_a_command_that_runs_a_script() -> None:
    """An exemption for a removed command would hide the next one."""
    exempt = {tuple(k.split(":")) for k in MakefileDogfooder(ROOT).no_live_demo}
    known = {(p, c) for p, f in FINDINGS.items() for c in f["command_scripts"]}
    assert exempt <= known


@pytest.mark.parametrize("plugin", FINDINGS)
def test_the_aggregate_runs_each_command_demo(plugin: str) -> None:
    """``demo-<plugin>-commands`` is what a person runs to see them all."""
    targets = MakefileAnalyzer(ROOT / "plugins" / plugin / "Makefile").targets
    aggregate = targets.get(f"demo-{plugin}-commands") or targets.get("demo-all")
    demos = {f"demo-{c}" for c in FINDINGS[plugin]["command_scripts"]} & set(targets)
    exempt = set(FINDINGS[plugin]["exempt_demos"])
    if not demos - exempt:
        pytest.skip("no command demo")
    assert aggregate is not None, demos
    pending, reached = [aggregate["name"]], set()
    while pending:
        name = pending.pop()
        if name in targets and name not in reached:
            reached.add(name)
            pending.extend(targets[name]["prerequisites"])
    assert demos - exempt <= reached
