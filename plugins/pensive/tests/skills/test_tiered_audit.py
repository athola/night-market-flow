"""Tests for the tiered audit skill.

Tests git-history analysis, escalation criteria matching,
and tier routing logic.
"""

from __future__ import annotations

import pytest

from pensive.skills.tiered_audit import (
    EscalationFlag,
    Tier1Results,
    should_escalate_to_tier2,
)

# --------------- churn hotspot tests ---------------


# --------------- fix-on-fix tests ---------------


# --------------- large diff tests ---------------


# --------------- new file cluster tests ---------------


# --------------- escalation decision tests ---------------


class TestEscalationDecision:
    """Feature: Decide whether to escalate from Tier 1 to Tier 2.

    As an auditor
    I want clear escalation criteria
    So that Tier 2 runs only when warranted.
    """

    @pytest.mark.unit
    def test_escalates_when_churn_flags_exist(self) -> None:
        """Scenario: Tier 1 found churn hotspots.

        Given Tier 1 results with 1 churn flag
        When checking escalation
        Then escalation is recommended.
        """
        results = Tier1Results(
            churn_flags=[
                EscalationFlag(
                    area="plugins/imbue",
                    reason="churn",
                    detail="4 files, 1 changed 3x",
                )
            ],
            fix_flags=[],
            large_diff_flags=[],
            new_cluster_flags=[],
        )
        assert should_escalate_to_tier2(results) is True

    @pytest.mark.unit
    def test_no_escalation_when_clean(self) -> None:
        """Scenario: Tier 1 found nothing.

        Given Tier 1 results with no flags
        When checking escalation
        Then no escalation is recommended.
        """
        results = Tier1Results(
            churn_flags=[],
            fix_flags=[],
            large_diff_flags=[],
            new_cluster_flags=[],
        )
        assert should_escalate_to_tier2(results) is False


# --------------- module path extraction edge cases ---------------
