"""Contract: a check that reached no result is reported apart (ADR-0037)."""

from __future__ import annotations

from pathlib import Path

import pytest

MODULE = (
    Path(__file__).resolve().parents[3]
    / "skills/proof-of-work/modules/verifier-integrity.md"
)


@pytest.mark.unit
@pytest.mark.parametrize(
    "clause",
    [
        "## Guard 9: tell no result apart from a result",
        "ran no test, timed out or could not start",
        "Count what ran",
        "Name a wrong implementation the criterion would reject",
        "List what the result takes on trust",
        "Ran: [how many tests or cases executed]",
        'Rests on: [skips, mocks, waived checks, or "none"]',
    ],
)
def test_the_guard_says(clause: str) -> None:
    assert clause in " ".join(MODULE.read_text(encoding="utf-8").split())
