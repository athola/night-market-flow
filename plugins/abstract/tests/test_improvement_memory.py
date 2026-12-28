"""Tests for ImprovementMemory persistent improvement insight store."""

from pathlib import Path

import pytest

from abstract.evidence import Verdict
from abstract.improvement_memory import ImprovementMemory, ImprovementOutcome

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def mem(tmp_path: Path) -> ImprovementMemory:
    """Fresh ImprovementMemory backed by a temp file."""
    return ImprovementMemory(tmp_path / "improvement_memory.json")


@pytest.fixture()
def mem_file(tmp_path: Path) -> Path:
    """Return the path used by the shared memory fixture."""
    return tmp_path / "improvement_memory.json"


# ---------------------------------------------------------------------------
# Insight recording
# ---------------------------------------------------------------------------


class TestRecordInsight:
    """Record synthesized insights with category validation."""

    def test_record_insight_valid_categories(self, mem: ImprovementMemory) -> None:
        """Scenario: All five valid categories are accepted
        Given a fresh memory store
        When record_insight is called with each valid category
        Then each call returns True and the insight is stored
        """
        for category in ImprovementMemory.CATEGORIES:
            result = mem.record_insight(
                skill_ref="abstract:test-skill",
                category=category,
                insight=f"Insight for {category}",
            )
            assert result is True, f"Expected True for category {category!r}"

        stored = mem.insights["abstract:test-skill"]
        assert len(stored) == len(ImprovementMemory.CATEGORIES)

    def test_record_insight_invalid_category(
        self, mem: ImprovementMemory, capsys: pytest.CaptureFixture
    ) -> None:
        """Scenario: Unknown category is rejected
        Given a fresh memory store
        When record_insight is called with an unknown category
        Then it returns False and emits a warning to stderr
        """
        result = mem.record_insight(
            skill_ref="abstract:test-skill",
            category="totally_made_up",
            insight="Should not be stored",
        )
        assert result is False
        captured = capsys.readouterr()
        assert "totally_made_up" in captured.err
        assert "abstract:test-skill" not in mem.insights  # nothing stored

    def test_record_insight_stores_evidence(self, mem: ImprovementMemory) -> None:
        """Scenario: Evidence list is persisted alongside the insight
        Given a fresh memory store
        When record_insight is called with an evidence list
        Then the stored entry contains that evidence
        """
        mem.record_insight(
            skill_ref="abstract:test-skill",
            category="causal_hypothesis",
            insight="Adding examples improved pass rate",
            evidence=["run-001", "run-002"],
        )
        entry = mem.insights["abstract:test-skill"][0]
        assert entry["evidence"] == ["run-001", "run-002"]

    def test_record_insight_defaults_evidence_to_empty(
        self, mem: ImprovementMemory
    ) -> None:
        """Scenario: Omitting evidence defaults to an empty list
        Given a fresh memory store
        When record_insight is called without evidence
        Then the stored entry has evidence = []
        """
        mem.record_insight(
            skill_ref="abstract:test-skill",
            category="strategy_success",
            insight="Works without evidence",
        )
        entry = mem.insights["abstract:test-skill"][0]
        assert entry["evidence"] == []


# ---------------------------------------------------------------------------
# Outcome recording
# ---------------------------------------------------------------------------


class TestRecordImprovementOutcome:
    """Record before/after scores and classify success/failure/neutral."""

    def test_record_improvement_outcome_success(self, mem: ImprovementMemory) -> None:
        """Scenario: a supported gain is classified as success
        Given a fresh memory store
        When an outcome with a gain verdict is recorded
        Then outcome_type is 'success' and improvement is positive
        """
        mem.record_improvement_outcome(
            skill_ref="abstract:test-skill",
            outcome=ImprovementOutcome(
                "v1.1", "Added concrete examples", 0.60, 0.80, verdict="gain"
            ),
        )
        outcome = mem.outcomes["abstract:test-skill"][0]
        assert outcome["outcome_type"] == "success"
        assert outcome["improvement"] == pytest.approx(0.20)

    def test_record_improvement_outcome_failure(self, mem: ImprovementMemory) -> None:
        """Scenario: a supported loss is classified as failure
        Given a fresh memory store
        When an outcome with a loss verdict is recorded
        Then outcome_type is 'failure' and improvement is negative
        """
        mem.record_improvement_outcome(
            skill_ref="abstract:test-skill",
            outcome=ImprovementOutcome(
                "v1.2", "Removed section headers", 0.80, 0.60, verdict="loss"
            ),
        )
        outcome = mem.outcomes["abstract:test-skill"][0]
        assert outcome["outcome_type"] == "failure"
        assert outcome["improvement"] == pytest.approx(-0.20)

    def test_record_improvement_outcome_neutral(self, mem: ImprovementMemory) -> None:
        """Scenario: a change nothing supports is classified as neutral
        Given a fresh memory store
        When a higher score is recorded with no verdict
        Then outcome_type is 'neutral', whatever the difference
        """
        mem.record_improvement_outcome(
            skill_ref="abstract:test-skill",
            outcome=ImprovementOutcome("v1.3", "Reformatted whitespace", 0.70, 0.90),
        )
        outcome = mem.outcomes["abstract:test-skill"][0]
        assert outcome["outcome_type"] == "neutral"
        assert outcome["improvement"] == pytest.approx(0.20)
        assert mem.get_effective_strategies() == []
        assert mem.get_failed_strategies() == []

    def test_an_outcome_stored_without_a_verdict_counts_for_nothing(
        self, mem: ImprovementMemory
    ) -> None:
        """Files from before ADR-0041 called any higher rate a success."""
        mem.outcomes["abstract:old"] = [
            {"improvement": 0.4, "outcome_type": "success"},
            {"improvement": -0.4, "outcome_type": "failure"},
        ]
        assert mem.get_effective_strategies() == []
        assert mem.get_failed_strategies() == []

    def test_record_improvement_outcome_stores_hypothesis(
        self, mem: ImprovementMemory
    ) -> None:
        """Scenario: Hypothesis is stored alongside the outcome
        Given a fresh memory store
        When an outcome is recorded with a hypothesis
        Then the stored entry contains that hypothesis
        """
        mem.record_improvement_outcome(
            skill_ref="abstract:test-skill",
            outcome=ImprovementOutcome(
                "v1.4",
                "Clarified output format",
                0.50,
                0.75,
                hypothesis="Explicit format constraints reduce ambiguity",
            ),
        )
        outcome = mem.outcomes["abstract:test-skill"][0]
        assert outcome["hypothesis"] == "Explicit format constraints reduce ambiguity"


# ---------------------------------------------------------------------------
# Retrieval: effective strategies
# ---------------------------------------------------------------------------


class TestGetEffectiveStrategies:
    """Filter and sort outcomes that crossed the improvement threshold."""

    def test_get_effective_strategies(self, mem: ImprovementMemory) -> None:
        """Scenario: Only outcomes meeting min_improvement threshold are returned
        Given outcomes with varying improvements
        When get_effective_strategies is called with default threshold 0.1
        Then only outcomes with improvement >= 0.1 are returned
        """
        mem.record_improvement_outcome(
            "abstract:skill-a",
            ImprovementOutcome("v1", "big win", 0.5, 0.8, verdict="gain"),
        )
        mem.record_improvement_outcome(
            "abstract:skill-a",
            ImprovementOutcome("v2", "tiny win", 0.5, 0.55, verdict="gain"),
        )
        mem.record_improvement_outcome(
            "abstract:skill-a",
            ImprovementOutcome("v3", "regression", 0.5, 0.3, verdict="loss"),
        )

        results = mem.get_effective_strategies(skill_ref="abstract:skill-a")
        assert len(results) == 1
        assert results[0]["change_summary"] == "big win"

    def test_get_effective_strategies_sorted_descending(
        self, mem: ImprovementMemory
    ) -> None:
        """Scenario: Results are sorted by improvement magnitude descending
        Given two successful outcomes with different improvement sizes
        When get_effective_strategies is called
        Then the larger improvement appears first
        """
        mem.record_improvement_outcome(
            "abstract:skill-a",
            ImprovementOutcome("v1", "medium", 0.5, 0.7, verdict="gain"),
        )
        mem.record_improvement_outcome(
            "abstract:skill-a",
            ImprovementOutcome("v2", "large", 0.5, 0.9, verdict="gain"),
        )

        results = mem.get_effective_strategies(skill_ref="abstract:skill-a")
        assert results[0]["change_summary"] == "large"
        assert results[1]["change_summary"] == "medium"

    def test_get_effective_strategies_skill_filter(
        self, mem: ImprovementMemory
    ) -> None:
        """Scenario: skill_ref filter scopes results to one skill
        Given outcomes for two different skills
        When get_effective_strategies is called with a specific skill_ref
        Then only outcomes for that skill are returned
        """
        mem.record_improvement_outcome(
            "abstract:skill-a",
            ImprovementOutcome("v1", "win for A", 0.5, 0.8, verdict="gain"),
        )
        mem.record_improvement_outcome(
            "abstract:skill-b",
            ImprovementOutcome("v1", "win for B", 0.5, 0.9, verdict="gain"),
        )

        results = mem.get_effective_strategies(skill_ref="abstract:skill-a")
        assert len(results) == 1
        assert results[0]["change_summary"] == "win for A"

    def test_get_effective_strategies_cross_skill_no_filter(
        self, mem: ImprovementMemory
    ) -> None:
        """Scenario: Omitting skill_ref returns effective strategies across all skills
        Given outcomes for two different skills
        When get_effective_strategies is called without a skill_ref
        Then results span all skills
        """
        mem.record_improvement_outcome(
            "abstract:skill-a",
            ImprovementOutcome("v1", "win for A", 0.5, 0.8, verdict="gain"),
        )
        mem.record_improvement_outcome(
            "abstract:skill-b",
            ImprovementOutcome("v1", "win for B", 0.5, 0.9, verdict="gain"),
        )

        results = mem.get_effective_strategies()
        assert len(results) == 2


# ---------------------------------------------------------------------------
# Retrieval: failed strategies
# ---------------------------------------------------------------------------


class TestGetFailedStrategies:
    """Filter outcomes that caused regression."""

    def test_get_failed_strategies(self, mem: ImprovementMemory) -> None:
        """Scenario: Only supported regressions are returned
        Given mixed outcomes
        When get_failed_strategies is called
        Then only outcomes with a loss verdict are returned
        """
        mem.record_improvement_outcome(
            "abstract:skill-a",
            ImprovementOutcome("v1", "good change", 0.5, 0.8, verdict="gain"),
        )
        mem.record_improvement_outcome(
            "abstract:skill-a",
            ImprovementOutcome("v2", "bad change", 0.8, 0.5, verdict="loss"),
        )
        mem.record_improvement_outcome(
            "abstract:skill-a", ImprovementOutcome("v3", "neutral change", 0.5, 0.5)
        )

        results = mem.get_failed_strategies(skill_ref="abstract:skill-a")
        assert len(results) == 1
        assert results[0]["change_summary"] == "bad change"

    def test_get_failed_strategies_empty_when_no_regressions(
        self, mem: ImprovementMemory
    ) -> None:
        """Scenario: No regressions returns empty list
        Given only successful outcomes
        When get_failed_strategies is called
        Then an empty list is returned
        """
        mem.record_improvement_outcome(
            "abstract:skill-a",
            ImprovementOutcome("v1", "good change", 0.5, 0.8, verdict="gain"),
        )
        assert mem.get_failed_strategies(skill_ref="abstract:skill-a") == []


# ---------------------------------------------------------------------------
# Retrieval: causal hypotheses
# ---------------------------------------------------------------------------


class TestGetCausalHypotheses:
    """Return only causal_hypothesis insights, most recent first."""

    def test_get_causal_hypotheses(self, mem: ImprovementMemory) -> None:
        """Scenario: Only causal_hypothesis category insights are returned
        Given insights of multiple categories
        When get_causal_hypotheses is called
        Then only causal_hypothesis entries are returned
        """
        mem.record_insight("abstract:test-skill", "causal_hypothesis", "Hypothesis A")
        mem.record_insight(
            "abstract:test-skill", "strategy_success", "Not a hypothesis"
        )
        mem.record_insight("abstract:test-skill", "causal_hypothesis", "Hypothesis B")

        results = mem.get_causal_hypotheses("abstract:test-skill")
        assert len(results) == 2
        assert all(r["category"] == "causal_hypothesis" for r in results)

    def test_get_causal_hypotheses_sorted_by_recency(
        self, mem: ImprovementMemory
    ) -> None:
        """Scenario: Results are sorted most recent first
        Given two causal hypotheses recorded in order
        When get_causal_hypotheses is called
        Then the more recently recorded one appears first
        """
        mem.record_insight(
            "abstract:test-skill", "causal_hypothesis", "Older hypothesis"
        )
        mem.record_insight(
            "abstract:test-skill", "causal_hypothesis", "Newer hypothesis"
        )

        results = mem.get_causal_hypotheses("abstract:test-skill")
        assert results[0]["insight"] == "Newer hypothesis"
        assert results[1]["insight"] == "Older hypothesis"

    def test_get_causal_hypotheses_empty_for_unknown_skill(
        self, mem: ImprovementMemory
    ) -> None:
        """Scenario: Unknown skill returns empty list
        Given an empty memory store
        When get_causal_hypotheses is called for a non-existent skill
        Then an empty list is returned
        """
        assert mem.get_causal_hypotheses("abstract:nonexistent") == []


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------


class TestPersistence:
    """Data survives instance recreation."""

    def test_persistence(self, tmp_path: Path) -> None:
        """Scenario: Written data is available after a new instance loads the file
        Given a memory store that has recorded insights and outcomes
        When a new ImprovementMemory instance is created from the same file
        Then the previously stored data is present
        """
        memory_file = tmp_path / "improvement_memory.json"

        first = ImprovementMemory(memory_file)
        first.record_insight("abstract:test-skill", "strategy_success", "It worked")
        first.record_improvement_outcome(
            "abstract:test-skill", ImprovementOutcome("v1", "Big change", 0.4, 0.9)
        )

        second = ImprovementMemory(memory_file)
        assert len(second.insights["abstract:test-skill"]) == 1
        assert len(second.outcomes["abstract:test-skill"]) == 1
        assert second.insights["abstract:test-skill"][0]["insight"] == "It worked"

    def test_corrupt_file(self, tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
        """Scenario: Corrupt JSON file is handled gracefully
        Given a memory file containing malformed JSON
        When ImprovementMemory is created
        Then it starts with empty state and emits a warning to stderr
        """
        memory_file = tmp_path / "improvement_memory.json"
        memory_file.write_text("{this is not valid json")

        mem = ImprovementMemory(memory_file)

        assert mem.insights == {}
        assert mem.outcomes == {}
        captured = capsys.readouterr()
        assert "corrupt" in captured.err


# ---------------------------------------------------------------------------
# Pruning
# ---------------------------------------------------------------------------


class TestPruning:
    """Exceeding limits prunes oldest entries."""

    def test_pruning_insights(self, mem: ImprovementMemory) -> None:
        """Scenario: Storing beyond MAX_INSIGHTS_PER_SKILL prunes oldest entries
        Given MAX_INSIGHTS_PER_SKILL + 5 insights recorded
        When insights are retrieved
        Then only MAX_INSIGHTS_PER_SKILL entries remain (the most recent)
        """
        limit = ImprovementMemory.MAX_INSIGHTS_PER_SKILL
        for i in range(limit + 5):
            mem.record_insight(
                "abstract:test-skill",
                "strategy_success",
                f"Insight number {i}",
            )

        stored = mem.insights["abstract:test-skill"]
        assert len(stored) == limit
        # Most recent entries are kept
        assert stored[-1]["insight"] == f"Insight number {limit + 4}"

    def test_pruning_outcomes(self, mem: ImprovementMemory) -> None:
        """Scenario: Storing beyond MAX_OUTCOMES_PER_SKILL prunes oldest entries
        Given MAX_OUTCOMES_PER_SKILL + 5 outcomes recorded
        When outcomes are retrieved
        Then only MAX_OUTCOMES_PER_SKILL entries remain (the most recent)
        """
        limit = ImprovementMemory.MAX_OUTCOMES_PER_SKILL
        for i in range(limit + 5):
            mem.record_improvement_outcome(
                "abstract:test-skill",
                ImprovementOutcome(f"v{i}", f"Change {i}", 0.5, 0.6),
            )

        stored = mem.outcomes["abstract:test-skill"]
        assert len(stored) == limit
        assert stored[-1]["change_summary"] == f"Change {limit + 4}"


class TestConcurrentSaves:
    """Parallel improvement runs save the memory at once (R1)."""

    def test_save_leaves_another_writers_temp_file_untouched(
        self, tmp_path: Path
    ) -> None:
        """A fixed ``<stem>.tmp`` let one save clobber another's half file."""
        memory_file = tmp_path / "improvement_memory.json"
        in_flight = memory_file.with_suffix(".tmp")
        in_flight.write_text("half written by another process")

        ImprovementMemory(memory_file)

        assert in_flight.read_text() == "half written by another process"
        assert memory_file.read_text().startswith("{")


def _outcome(version: str, verdict: Verdict, tasks: tuple[str, ...] = ()):
    return ImprovementOutcome(version, "edit", 0.5, 0.5, verdict=verdict, tasks=tasks)


class TestEditsWithoutAGain:
    """ADR-0042: a loop that shows nothing for its edits has to stop."""

    def test_a_skill_stalls_on_the_third_edit_without_a_gain(
        self, mem: ImprovementMemory
    ) -> None:
        for n, verdict in enumerate(["loss", "unproven"]):
            mem.record_improvement_outcome("a:s", _outcome(f"1.{n}.0", verdict))
        assert mem.get_stalled_skills() == []
        mem.record_improvement_outcome("a:s", _outcome("1.2.0", "unproven"))
        assert mem.get_stalled_skills() == ["a:s"]

    def test_a_gain_starts_the_count_again(self, mem: ImprovementMemory) -> None:
        for n, verdict in enumerate(["unproven"] * 3 + ["gain"] + ["unproven"] * 2):
            mem.record_improvement_outcome("a:s", _outcome(f"1.{n}.0", verdict))
        assert mem.get_stalled_skills() == []

    def test_two_outcomes_of_one_edit_count_once(self, mem: ImprovementMemory) -> None:
        """A paired comparison and a closed window both report on one edit."""
        for version in ("1.1.0", "1.1.0", "1.2.0", "1.2.0"):
            mem.record_improvement_outcome("a:s", _outcome(version, "unproven"))
        assert mem.get_stalled_skills() == []

    def test_an_edit_shown_to_help_is_not_undone_by_its_own_window(
        self, mem: ImprovementMemory
    ) -> None:
        for version, verdict in [
            ("1.1.0", "gain"),
            ("1.1.0", "unproven"),
            ("1.2.0", "unproven"),
            ("1.3.0", "unproven"),
        ]:
            mem.record_improvement_outcome("a:s", _outcome(version, verdict))
        assert mem.get_stalled_skills() == []

    def test_outcomes_stored_before_verdicts_do_not_stall_a_skill(
        self, mem: ImprovementMemory
    ) -> None:
        mem.outcomes["a:s"] = [{"version": f"1.{n}.0"} for n in range(9)]
        assert mem.get_stalled_skills() == []


def test_spent_tasks_belong_to_one_skill_and_survive_a_reload(
    mem: ImprovementMemory,
) -> None:
    mem.outcomes["a:s"] = [{"verdict": "gain"}]  # stored before tasks were
    mem.record_improvement_outcome("a:s", _outcome("1.1.0", "gain", ("x", "y")))
    mem.record_improvement_outcome("a:s", _outcome("1.2.0", "loss", ("z",)))
    mem.record_improvement_outcome("b:s", _outcome("1.1.0", "gain", ("other",)))

    assert ImprovementMemory(mem.memory_file).spent_tasks("a:s") == {"x", "y", "z"}
