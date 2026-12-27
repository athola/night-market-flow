"""Write scopes go to the job that writes, not to the whole workflow.

``cross-framework-publish.yml`` granted ``contents: write`` at the top, so
two jobs that only read an artifact and write a step summary could push
to the repository. Only ``build-and-release`` creates a release.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

WORKFLOW = (
    Path(__file__).resolve().parents[1]
    / ".github"
    / "workflows"
    / "cross-framework-publish.yml"
)


def test_the_workflow_default_is_read_only() -> None:
    workflow = yaml.safe_load(WORKFLOW.read_text())
    assert workflow["permissions"] == {"contents": "read"}


def test_only_the_release_job_can_write_contents() -> None:
    jobs = yaml.safe_load(WORKFLOW.read_text())["jobs"]
    writers = sorted(
        name
        for name, job in jobs.items()
        if (job.get("permissions") or {}).get("contents") == "write"
    )
    assert writers == ["build-and-release"]


def test_the_python39_compat_workflow_is_read_only() -> None:
    """With no block, its jobs ran with the repository's default token scope."""
    compat = WORKFLOW.with_name("python39-compat.yml")
    workflow = yaml.safe_load(compat.read_text())
    assert workflow["permissions"] == {"contents": "read"}
    assert all("permissions" not in job for job in workflow["jobs"].values())


WORKFLOWS = sorted(WORKFLOW.parent.glob("*.y*ml"))


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_every_workflow_states_its_token_scope(path: Path) -> None:
    """Without a block, a job's token has whatever the repository defaults to.

    A job that needs more says so itself.
    """
    permissions = yaml.safe_load(path.read_text()).get("permissions")
    assert isinstance(permissions, dict), f"{path.name} has no permissions block"
    assert "write" not in permissions.values(), "grant it to the job that writes"


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_no_checkout_leaves_the_token_on_disk(path: Path) -> None:
    """By default checkout keeps the token where every later step can read it.

    No job here pushes or fetches with git, so no job needs it kept.
    """
    jobs = yaml.safe_load(path.read_text())["jobs"]
    keeps = [
        name
        for name, job in jobs.items()
        for step in job.get("steps", [])
        if step.get("uses", "").startswith("actions/checkout@")
        and (step.get("with") or {}).get("persist-credentials") is not False
    ]
    assert not keeps, f"{path.name}: {keeps}"


def test_the_supply_chain_scan_runs_in_ci() -> None:
    """The scan ran only when someone typed its make target."""
    jobs = yaml.safe_load(WORKFLOW.with_name("security.yml").read_text())["jobs"]
    steps = [step for job in jobs.values() for step in job["steps"]]
    scans = [s for s in steps if "supply_chain_scan.py" in s.get("run", "")]
    assert len(scans) == 1
    assert not scans[0].get("continue-on-error"), "a finding must fail the job"
