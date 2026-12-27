"""Contract: first-run results and untested areas are reported (ADR-0035)."""

from __future__ import annotations

from pathlib import Path

import pytest

SKILLS = Path(__file__).resolve().parents[3] / "skills"
PROOF = SKILLS / "proof-of-work"
MASTERY = SKILLS / "assisted-mastery"


def _flat(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


@pytest.mark.unit
def test_retries_are_reported_apart_from_the_first_run() -> None:
    text = _flat(PROOF / "modules" / "verifier-integrity.md")
    assert "## Guard 8: report the first run apart from the last" in text
    assert "passed on the third run" in text


@pytest.mark.unit
def test_completion_names_what_was_not_tested() -> None:
    skill = _flat(PROOF / "SKILL.md")
    assert "names what was not tested" in skill
    assert "how many runs it took" in skill


@pytest.mark.unit
def test_help_fades_on_later_unaided_work() -> None:
    text = _flat(MASTERY / "modules" / "modes-and-fading.md")
    assert "in a later session" in text
    assert "`holding`" in text


@pytest.mark.unit
def test_the_research_basis_keeps_the_null_result() -> None:
    """The evidence on skill loss conflicts, and the page has to say so."""
    text = _flat(MASTERY / "modules" / "research-basis.md")
    assert "2601.20245" in text
    assert "no upskilling or deskilling" in text
