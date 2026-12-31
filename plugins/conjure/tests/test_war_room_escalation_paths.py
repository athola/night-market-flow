"""What the lightweight panel asked for decides what escalation adds."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from scripts.war_room import ExpertInfo, WarRoomOrchestrator, WarRoomSession
from scripts.war_room.models import MerkleDAG


@pytest.fixture
def orchestrator(tmp_path: Path) -> WarRoomOrchestrator:
    """Create an orchestrator with a temporary Strategeion path."""
    return WarRoomOrchestrator(strategeion_path=tmp_path)


def _lightweight() -> WarRoomSession:
    return WarRoomSession(
        session_id="lw", problem_statement="Simple problem", mode="lightweight"
    )


async def _develop(
    orchestrator: WarRoomOrchestrator, answers: dict[str, str]
) -> WarRoomSession:
    session = _lightweight()
    with patch.object(
        orchestrator, "_invoke_parallel", new_callable=AsyncMock
    ) as parallel:
        parallel.return_value = answers
        await orchestrator._phase_coa_development(session)
    return session


@pytest.mark.asyncio
async def test_lightweight_does_not_escalate_when_every_asked_expert_answered(
    orchestrator: WarRoomOrchestrator,
) -> None:
    """One plan is all that lightweight mode asks for."""
    session = await _develop(orchestrator, {"chief_strategist": "one plan"})

    assert await orchestrator._should_escalate(session) is False


@pytest.mark.asyncio
async def test_lightweight_escalates_when_the_asked_expert_failed(
    orchestrator: WarRoomOrchestrator,
) -> None:
    """No plan at all leaves the later phases nothing to judge."""
    session = await _develop(orchestrator, {})

    assert await orchestrator._should_escalate(session) is True


@pytest.mark.asyncio
async def test_escalation_consults_the_intel_officer_skipped_by_lightweight(
    orchestrator: WarRoomOrchestrator,
) -> None:
    """Escalating adds the missing report and keeps the scout's."""
    session = _lightweight()
    with (
        patch.object(
            orchestrator, "_invoke_parallel", new_callable=AsyncMock
        ) as parallel,
        patch.object(orchestrator, "_invoke_expert", new_callable=AsyncMock) as one,
    ):
        parallel.return_value = {"scout": "scout report"}
        await orchestrator._phase_intel(session, None)
        session.artifacts["coa"] = {"raw_coas": {}, "count": 0}
        parallel.return_value = {}
        one.return_value = "officer report"
        await orchestrator._escalate(session, None)

    assert [call.args[0] for call in one.call_args_list] == ["intelligence_officer"]
    assert session.artifacts["intel"]["intel_report"] == "officer report"


def test_anonymized_view_holds_only_the_latest_revision_per_expert() -> None:
    """Voters would otherwise weigh a plan its author has withdrawn."""
    dag = MerkleDAG(session_id="revisions")
    strategist = ExpertInfo(role="Strategist", model="m")
    tactician = ExpertInfo(role="Tactician", model="m")
    for content, round_number, expert in (
        ("first plan", 1, strategist),
        ("other plan", 1, tactician),
        ("revised plan", 2, strategist),
    ):
        dag.add_contribution(
            content=content, phase="coa", round_number=round_number, expert=expert
        )

    view = dag.get_anonymized_view(phase="coa")

    assert [entry["content"] for entry in view] == ["other plan", "revised plan"]
    assert len(dag.unseal()) == 3
