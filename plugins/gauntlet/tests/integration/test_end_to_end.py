"""End-to-end integration tests for the gauntlet plugin."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from gauntlet.challenges import generate_challenge, select_challenge_type
from gauntlet.extraction import extract_from_file
from gauntlet.knowledge_store import KnowledgeStore
from gauntlet.models import AnswerRecord, DeveloperProgress
from gauntlet.progress import ProgressTracker
from gauntlet.scoring import evaluate_answer

# ---------------------------------------------------------------------------
# Feature: Full challenge loop
# ---------------------------------------------------------------------------


class TestFullChallengeLoop:
    """
    Feature: End-to-end challenge loop

    As a developer using gauntlet
    I want to go from code extraction through challenge evaluation to
    progress recording in a single flow
    So that every component integrates correctly
    """

    @pytest.mark.integration
    def test_extract_challenge_evaluate_record(self, tmp_path: Path) -> None:
        """
        Scenario: Full loop from file extraction to recorded answer
        Given a Python source file with a documented function
        When extract_from_file, KnowledgeStore.save, generate_challenge,
             evaluate_answer, and ProgressTracker.record_answer are called
             in sequence
        Then the progress history contains exactly one answer record with
             a valid result
        """
        # Arrange: write a Python source file
        src = tmp_path / "billing.py"
        src.write_text(
            textwrap.dedent(
                """\
                from __future__ import annotations


                def calculate_discount(price: float, tier: str) -> float:
                    \"\"\"Calculate business discount based on customer tier.

                    Business rules:
                    - Gold tier receives a 20 percent discount.
                    - Standard tier receives no discount.
                    \"\"\"
                    if tier == "gold":
                        return price * 0.80
                    return price
                """
            )
        )

        # Act 1: extract
        entries = extract_from_file(src)
        assert len(entries) >= 1, "Expected at least one entry from extraction"

        # Act 2: save to knowledge store
        gauntlet_dir = tmp_path / ".gauntlet"
        store = KnowledgeStore(gauntlet_dir)
        store.save(entries)
        assert (gauntlet_dir / "knowledge.json").exists()

        # Act 3: generate a challenge
        entry = entries[0]
        challenge = generate_challenge(entry, "multiple_choice")
        assert challenge.prompt
        assert challenge.answer

        # Act 4: evaluate an answer (use the correct answer)
        result = evaluate_answer(challenge, challenge.answer)
        assert result in ("pass", "partial", "fail")

        # Act 5: record the answer
        tracker = ProgressTracker(gauntlet_dir)
        progress = DeveloperProgress(developer_id="dev@example.com")
        tracker.record_answer(
            progress=progress,
            record=AnswerRecord(
                challenge_id=challenge.id,
                knowledge_entry_id=entry.id,
                challenge_type=challenge.type,
                category=entry.category,
                difficulty=entry.difficulty,
                result=result,
            ),
        )

        # Assert: progress was persisted and has one record
        loaded = tracker.get_or_create("dev@example.com")
        assert len(loaded.history) == 1
        assert loaded.history[0].result in ("pass", "partial", "fail")

    @pytest.mark.integration
    def test_adaptive_selection_after_multiple_answers(self, tmp_path: Path) -> None:
        """
        Scenario: Adaptive type selection shifts after repeated correct answers
        Given a developer with a streak of 3 correct multiple_choice answers
        When select_challenge_type is called
        Then multiple_choice gets lower weight and other types have higher
             relative weight (the returned type may vary, but selection
             completes without error)
        """
        # Arrange: build progress with 3 passing multiple_choice answers
        gauntlet_dir = tmp_path / ".gauntlet"
        tracker = ProgressTracker(gauntlet_dir)
        progress = DeveloperProgress(developer_id="dev@example.com")

        src = tmp_path / "mod.py"
        src.write_text('def do_thing():\n    """architecture pattern."""\n    pass\n')
        entries = extract_from_file(src)
        assert entries

        store = KnowledgeStore(gauntlet_dir)
        store.save(entries)

        for _ in range(3):
            challenge = generate_challenge(entries[0], "multiple_choice")
            tracker.record_answer(
                progress=progress,
                record=AnswerRecord(
                    challenge_id=challenge.id,
                    knowledge_entry_id=entries[0].id,
                    challenge_type="multiple_choice",
                    category=entries[0].category,
                    difficulty=entries[0].difficulty,
                    result="pass",
                ),
            )

        # Act: select a challenge type
        selected = select_challenge_type(progress)

        # Assert: a valid type is returned
        valid_types = {
            "multiple_choice",
            "code_completion",
            "trace",
            "explain_why",
            "spot_bug",
            "dependency_map",
        }
        assert selected in valid_types
