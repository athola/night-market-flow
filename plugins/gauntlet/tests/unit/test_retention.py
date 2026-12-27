"""First-answer scoring, withheld credit, and delayed retests (ADR-0035)."""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import subprocess
from pathlib import Path

import pytest
from answer_evaluator import main as answer_main
from challenge_engine import main as engine_main
from progress_tracker import main as progress_main

from gauntlet.challenges import (
    CHALLENGE_TYPES,
    generate_challenge,
    select_challenge_type,
)
from gauntlet.models import AnswerRecord, DeveloperProgress, KnowledgeEntry
from gauntlet.problem_bank import bank_problem_to_challenge, load_bank
from gauntlet.progress import ProgressTracker
from gauntlet.retention import Status, calibration, retention_by_entry

T0 = dt.datetime(2026, 1, 1, 9, 0, tzinfo=dt.timezone.utc)
DEV = "dev@example.com"


def _record(challenge: str, at: dt.datetime = T0, **over: object) -> AnswerRecord:
    fields: dict = {
        "challenge_id": challenge,
        "knowledge_entry_id": "ke-1",
        "challenge_type": "trace",
        "category": "data_flow",
        "difficulty": 2,
        "result": "pass",
        "answered_at": at.isoformat(),
    }
    fields.update(over)
    return AnswerRecord.from_dict(fields)


def _after(**delta: float) -> dt.datetime:
    return T0 + dt.timedelta(**delta)


@pytest.mark.unit
class TestFirstAnswerCounts:
    """Feature: a retry is kept, and neither earns nor costs anything."""

    def test_a_retry_does_not_change_accuracy_or_streak(
        self, tmp_gauntlet_dir: Path
    ) -> None:
        tracker = ProgressTracker(tmp_gauntlet_dir)
        progress = tracker.get_or_create(DEV)
        assert tracker.record_answer(progress, _record("c1", result="fail")) is True
        assert tracker.record_answer(progress, _record("c1", result="pass")) is False

        assert len(progress.history) == 2
        assert progress.overall_accuracy() == 0.0
        assert progress.category_accuracy("data_flow") == 0.0
        assert progress.streak == 0

    def test_a_failed_retry_does_not_break_a_streak(
        self, tmp_gauntlet_dir: Path
    ) -> None:
        tracker = ProgressTracker(tmp_gauntlet_dir)
        progress = tracker.get_or_create(DEV)
        tracker.record_answer(progress, _record("c1"))
        tracker.record_answer(progress, _record("c1", result="fail"))
        assert progress.streak == 1
        assert progress.overall_accuracy() == 1.0

    @pytest.mark.parametrize("why", ["guess", "hint", "reason"])
    def test_a_withheld_pass_earns_nothing(
        self, tmp_gauntlet_dir: Path, why: str
    ) -> None:
        tracker = ProgressTracker(tmp_gauntlet_dir)
        progress = tracker.get_or_create(DEV)
        tracker.record_answer(progress, _record("c1", withheld=why))
        assert progress.overall_accuracy() == 0.0
        assert progress.streak == 0
        assert retention_by_entry(progress.history)["ke-1"].status is Status.OPEN


@pytest.mark.unit
class TestStoredRecords:
    """Feature: progress files written before these fields still load."""

    def test_a_record_without_the_new_fields_loads(
        self, tmp_gauntlet_dir: Path
    ) -> None:
        old = _record("c1").to_dict()
        for added in ("confidence", "withheld"):
            old.pop(added)
        path = tmp_gauntlet_dir / "progress" / "dev_example.com.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(
            json.dumps({"developer_id": DEV, "history": [old], "streak": 1})
        )
        progress = ProgressTracker(tmp_gauntlet_dir).get_or_create(DEV)
        assert len(progress.history) == 1
        assert progress.overall_accuracy() == 1.0
        assert not list(path.parent.glob("*.corrupt"))

    @pytest.mark.parametrize(
        "bad",
        [
            {"confidence": "very"},
            {"withheld": "x"},
            {"challenge_id": ["a"]},
            {"knowledge_entry_id": 5},
            {"category": None},
        ],
    )
    def test_an_unusable_value_is_rejected(self, bad: dict) -> None:
        with pytest.raises((ValueError, TypeError)):
            _record("c1", **bad)

    @pytest.mark.parametrize(
        "stamp", ["noon", 5, None, ["x"], "9999-12-31T23:00:00+00:00"]
    )
    def test_a_bad_timestamp_never_stops_selection(
        self, tmp_gauntlet_dir: Path, stamp: object
    ) -> None:
        """The commit gate runs this path, and an exception there denies.

        The record still counts toward accuracy. Only its timing is unknown.
        """
        stored = {**_record("c1").to_dict(), "answered_at": stamp}
        path = tmp_gauntlet_dir / "progress" / "dev_example.com.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps({"developer_id": DEV, "history": [stored]}))

        tracker = ProgressTracker(tmp_gauntlet_dir)
        progress = tracker.get_or_create(DEV)
        assert tracker.select_entry(progress, [_entry("ke-1")]).id == "ke-1"
        assert progress.overall_accuracy() == 1.0

    def test_new_fields_survive_a_round_trip(self) -> None:
        record = _record("c1", confidence="sure", withheld="reason")
        assert (
            AnswerRecord.from_dict(json.loads(json.dumps(record.to_dict()))) == record
        )


@pytest.mark.unit
class TestRetention:
    """Feature: only a pass after a gap moves an entry forward."""

    @staticmethod
    def _state(*records: AnswerRecord):
        return retention_by_entry(records)["ke-1"]

    def test_a_first_pass_is_retesting_and_due_in_a_week(self) -> None:
        state = self._state(_record("c1"))
        assert state.status is Status.RETESTING
        assert not state.is_due(_after(days=6))
        assert state.is_due(_after(days=7))

    def test_a_pass_the_same_morning_does_not_advance_it(self) -> None:
        state = self._state(_record("c1"), _record("c2", _after(hours=2)))
        assert state.status is Status.RETESTING

    def test_two_cold_passes_hold_and_come_back_in_a_month(self) -> None:
        state = self._state(_record("c1"), _record("c2", _after(days=7)))
        assert state.status is Status.HOLDING
        assert not state.is_due(_after(days=36))
        assert state.is_due(_after(days=37))

    def test_a_miss_reopens_a_held_entry(self) -> None:
        state = self._state(
            _record("c1"),
            _record("c2", _after(days=7)),
            _record("c3", _after(days=40), result="partial"),
        )
        assert state.status is Status.OPEN
        assert not state.is_due(_after(days=40, hours=1))
        assert state.is_due(_after(days=40, hours=12))

    def test_a_pass_right_after_a_miss_stays_open(self) -> None:
        """The explanation was just shown, so the pass measures reading."""
        state = self._state(
            _record("c1", result="fail"), _record("c2", _after(minutes=5))
        )
        assert state.status is Status.OPEN

    def test_a_retry_is_exposure_even_though_it_is_not_scored(self) -> None:
        state = self._state(
            _record("c1", result="fail"),
            _record("c1", _after(hours=20)),
            _record("c2", _after(hours=21)),
        )
        assert state.status is Status.OPEN

    def test_sure_but_wrong_clears_only_once_it_holds(self) -> None:
        miss = _record("c1", result="fail", confidence="sure")
        first = _record("c2", _after(days=1))
        second = _record("c3", _after(days=8))
        assert self._state(miss).sure_but_wrong
        assert self._state(miss, first).sure_but_wrong
        assert not self._state(miss, first, second).sure_but_wrong

    def test_an_unsure_miss_is_not_sure_but_wrong(self) -> None:
        assert not self._state(
            _record("c1", result="fail", confidence="unsure")
        ).sure_but_wrong

    def test_a_naive_timestamp_is_read_as_utc(self) -> None:
        state = self._state(_record("c1", answered_at="2026-01-01T09:00:00"))
        assert state.is_due(_after(days=7))


@pytest.mark.unit
def test_calibration_counts_first_answers_with_a_stated_confidence() -> None:
    history = [
        _record("c1", confidence="sure"),
        _record("c2", confidence="sure", result="fail"),
        _record("c2", confidence="sure"),
        _record("c3", confidence="unsure", withheld="guess"),
        _record("c4"),
    ]
    assert calibration(history) == {
        "sure": {"answers": 2, "right": 1},
        "unsure": {"answers": 1, "right": 0},
    }


def _entry(entry_id: str) -> KnowledgeEntry:
    return KnowledgeEntry(
        id=entry_id,
        category="data_flow",
        module="billing",
        concept="Pro-rata",
        detail="Charge based on the days remaining in the period.",
        difficulty=2,
        extracted_at="2026-01-01T00:00:00",
        source="code",
        related_files=["src/billing.py"],
    )


@pytest.mark.unit
class TestSelection:
    """Feature: a due entry is drawn more, and asked a different way."""

    def test_a_due_entry_outweighs_one_that_is_not(
        self, tmp_gauntlet_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        progress = DeveloperProgress(DEV)
        for entry, at in (("due", T0), ("fresh", _after(days=6))):
            progress.history.append(_record(entry, at, knowledge_entry_id=entry))
            progress.last_seen[entry] = at.isoformat()
        seen: list[list[float]] = []

        def choices(population, weights, k):
            seen.append(weights)
            return [population[0]]

        monkeypatch.setattr("gauntlet.progress.random.choices", choices)
        ProgressTracker(tmp_gauntlet_dir).select_entry(
            progress, [_entry("due"), _entry("fresh")], now=_after(days=8)
        )
        assert seen[0][0] > seen[0][1]

    def test_a_retest_changes_the_question_type(self) -> None:
        progress = DeveloperProgress(DEV, history=[_record("c1")])
        drawn = {select_challenge_type(progress, "ke-1") for _ in range(300)}
        assert "trace" not in drawn
        assert drawn == set(CHALLENGE_TYPES) - {"trace"}

    def test_another_entry_may_use_any_type(self) -> None:
        progress = DeveloperProgress(DEV, history=[_record("c1")])
        assert "trace" in {select_challenge_type(progress, "other") for _ in range(600)}


def _run(main, *argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(list(argv))
    return code, out.getvalue()


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Create a git repository with one knowledge entry and a configured email."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", DEV], cwd=tmp_path, check=True)
    gauntlet_dir = tmp_path / ".gauntlet"
    gauntlet_dir.mkdir()
    (gauntlet_dir / "knowledge.json").write_text(json.dumps([_entry("ke-1").to_dict()]))
    monkeypatch.chdir(tmp_path)
    return gauntlet_dir


@pytest.mark.unit
class TestTheLoopRecords:
    """Feature: a scored answer reaches the store the selector reads.

    The challenge skill said "record result" and no command did it, so
    adaptive selection had no history to adapt to.
    """

    def _ask(self, project: Path) -> Path:
        code, out = _run(engine_main, str(project), "--type", "multiple_choice")
        assert code == 0
        path = project.parent / "challenge.json"
        path.write_text(out)
        return path

    def _stats(self, project: Path) -> dict:
        code, out = _run(
            progress_main, str(project), "--developer", DEV, "--format", "json"
        )
        assert code == 0
        return json.loads(out)

    def test_engine_to_evaluator_to_stats(self, project: Path) -> None:
        path = self._ask(project)
        answer = json.loads(path.read_text())["answer"]
        code, out = _run(
            answer_main, str(path), answer, "--record", str(project),
            "--confidence", "sure",
        )  # fmt: skip
        assert (code, out.splitlines()[0]) == (0, "pass")

        stats = self._stats(project)
        assert stats["total_challenges"] == 1
        assert stats["by_category"]["data_flow"] == 1.0
        assert stats["retention"] == {
            "untested": 0, "open": 0, "retesting": 1, "holding": 0,
        }  # fmt: skip
        assert stats["calibration"]["sure"] == {"answers": 1, "right": 1}

    def test_scoring_without_record_writes_nothing(self, project: Path) -> None:
        assert _run(answer_main, str(self._ask(project)), "Z")[0] == 0
        assert not (project / "progress").exists()

    def test_answer_details_need_somewhere_to_go(self, project: Path) -> None:
        path = self._ask(project)
        with contextlib.redirect_stderr(io.StringIO()), pytest.raises(SystemExit):
            answer_main([str(path), "A", "--confidence", "sure"])

    def test_a_gate_miss_then_pass_releases_but_earns_nothing(
        self, project: Path
    ) -> None:
        """The answer was shown after the miss, and the same question returned."""
        (project.parent / "a.py").write_text("x = 1\n")
        subprocess.run(["git", "add", "a.py"], cwd=project.parent, check=True)
        state = project / "state"
        state.mkdir()
        challenge = json.loads(self._ask(project).read_text())
        (state / "pending_challenge.json").write_text(json.dumps(challenge))

        assert _run(answer_main, "-", "Z", "--gate")[0] == 0
        assert _run(answer_main, "-", challenge["answer"], "--gate")[0] == 0

        assert (state / "pass_token.json").exists()
        stats = self._stats(project)
        assert stats["total_challenges"] == 2
        assert stats["accuracy"] == 0.0
        assert stats["retention"]["open"] == 1

    def test_a_gate_pass_releases_when_the_answer_cannot_be_saved(
        self, project: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (project.parent / "a.py").write_text("x = 1\n")
        subprocess.run(["git", "add", "a.py"], cwd=project.parent, check=True)
        (project / "state").mkdir()
        challenge = self._ask(project).read_text()
        (project / "state" / "pending_challenge.json").write_text(challenge)
        (project / "progress").write_text("a file where the directory belongs")

        answer = json.loads(challenge)["answer"]
        assert _run(answer_main, "-", answer, "--gate")[0] == 0
        assert (project / "state" / "pass_token.json").exists()
        assert "not recorded" in capsys.readouterr().err

    def test_a_plain_record_that_cannot_be_saved_is_an_error(
        self, project: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        path = self._ask(project)
        (project / "progress").write_text("a file where the directory belongs")
        assert _run(answer_main, str(path), "Z", "--record", str(project))[0] == 1
        assert "not recorded" in capsys.readouterr().err

    def test_only_entries_the_engine_can_ask_are_listed_as_due(
        self, project: Path
    ) -> None:
        """A review probe has no entry to draw, so it could never come off."""
        old = "2026-01-01T09:00:00+00:00"
        history = [
            _record("c1", result="fail", answered_at=old).to_dict(),
            _record("p1", result="fail", knowledge_entry_id="pr:1:a.py:8").to_dict(),
        ]
        (project / "progress").mkdir()
        (project / "progress" / "dev_example.com.json").write_text(
            json.dumps({"developer_id": DEV, "history": history})
        )
        assert self._stats(project)["due_for_retest"] == ["ke-1"]

    def test_holding_entries_are_named(self, project: Path) -> None:
        history = [
            _record("c1").to_dict(),
            _record("c2", _after(days=7)).to_dict(),
        ]
        (project / "progress").mkdir()
        (project / "progress" / "dev_example.com.json").write_text(
            json.dumps({"developer_id": DEV, "history": history})
        )
        assert self._stats(project)["holding_entries"] == ["ke-1"]
        assert (
            "Holding: ke-1" in _run(progress_main, str(project), "--developer", DEV)[1]
        )

    def test_the_question_does_not_print_its_hint(self, project: Path) -> None:
        code, out = _run(
            engine_main, str(project), "--type", "trace", "--format", "text"
        )
        assert code == 0
        assert "Start from the entry point" not in out


@pytest.mark.unit
class TestUntestedIsNotZero:
    """Feature: silence is reported as silence."""

    def test_json_uses_null_and_lists_the_untested(self, project: Path) -> None:
        _, out = _run(progress_main, str(project), "--format", "json")
        stats = json.loads(out)
        assert stats["accuracy"] is None
        assert set(stats["by_category"].values()) == {None}
        assert "data_flow" in stats["untested_categories"]
        assert stats["retention"]["untested"] == 1

    def test_text_says_untested(self, project: Path) -> None:
        _, out = _run(progress_main, str(project))
        assert "untested" in out
        assert "0.0%" not in out

    def test_a_category_outside_the_seven_is_still_shown(self, project: Path) -> None:
        payload = _record(
            "b1", category="graphs", knowledge_entry_id="bank:1"
        ).to_dict()
        _run(progress_main, str(project), "--record", json.dumps(payload))
        _, out = _run(progress_main, str(project), "--format", "json")
        assert json.loads(out)["by_category"]["graphs"] == 1.0


@pytest.mark.unit
def test_every_challenge_source_names_a_category() -> None:
    assert generate_challenge(_entry("ke-1"), "trace").category == "data_flow"
    assert generate_challenge(_entry("ke-1"), "multiple_choice").category == "data_flow"
    problem = load_bank()[0]
    assert bank_problem_to_challenge(problem).category == problem.category
