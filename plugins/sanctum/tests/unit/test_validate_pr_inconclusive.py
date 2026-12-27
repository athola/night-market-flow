"""validate-pr defines the INCONCLUSIVE result that its totals count."""

from __future__ import annotations

from pathlib import Path

COMMAND = Path(__file__).resolve().parents[2] / "commands" / "validate-pr.md"


def test_inconclusive_is_defined_and_is_not_a_pass() -> None:
    """GIVEN a step that reached no result, THEN the command names it apart."""
    text = " ".join(COMMAND.read_text(encoding="utf-8").split())
    assert "INCONCLUSIVE means the step reached no result" in text
    assert "ran no test" in text
    assert "Never count it as PASS" in text
