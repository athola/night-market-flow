"""Ids, paths and answers of the entries challenges are drawn from."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

from gauntlet.challenges import CHALLENGE_TYPES, generate_challenge
from gauntlet.extraction import extract_from_directory, extract_from_file
from gauntlet.knowledge_store import KnowledgeStore
from gauntlet.models import AnswerRecord
from gauntlet.progress import ProgressTracker
from gauntlet.scoring import evaluate_answer

_ROOT = Path(__file__).parents[2]
for _sub in ("scripts", "hooks"):
    sys.path.insert(0, str(_ROOT / _sub))

import challenge_engine  # noqa: E402 - needs scripts/ on the path
import extractor  # noqa: E402 - needs scripts/ on the path
import precommit_gate  # noqa: E402 - needs hooks/ on the path
import progress_tracker  # noqa: E402 - needs scripts/ on the path

_SOURCE = '''
class A:
    def run(self):
        """Apply the business discount rule once."""

class B:
    def run(self):
        """Retry the request after an error."""

def undocumented():
    pass
'''


def _legacy_id(module: str, name: str) -> str:
    return hashlib.sha256(f"{module}:{name}".encode()).hexdigest()[:12]


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / ".git").mkdir()
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "mod.py").write_text(_SOURCE)
    return tmp_path


def test_same_named_methods_get_distinct_ids(project: Path) -> None:
    entries = extract_from_file(project / "pkg" / "mod.py")

    assert len({e.id for e in entries}) == len(entries)
    assert {"A.run", "B.run"} <= {e.concept for e in entries}


def test_same_named_modules_get_distinct_ids(project: Path) -> None:
    (project / "other").mkdir()
    (project / "other" / "mod.py").write_text(_SOURCE)

    entries = extract_from_directory(project)

    assert len({e.id for e in entries}) == len(entries)


def test_related_files_are_relative_to_the_repository(project: Path) -> None:
    for target in (project, project / "pkg"):
        entries = extract_from_directory(target.resolve())
        assert {f for e in entries for f in e.related_files} == {"pkg/mod.py"}


def test_entry_without_detail_is_stored_but_never_asked(project: Path) -> None:
    gauntlet_dir = project / ".gauntlet"
    entries = extract_from_directory(project)
    KnowledgeStore(gauntlet_dir).save(entries)
    bare = next(e for e in entries if e.concept == "undocumented")

    assert bare.id in {e.id for e in KnowledgeStore(gauntlet_dir).load()}
    for challenge_type in CHALLENGE_TYPES:
        with pytest.raises(ValueError, match="no detail"):
            generate_challenge(bare, challenge_type)
    for _ in range(40):
        challenge = precommit_gate.generate_challenge_for_files(
            gauntlet_dir, ["pkg/mod.py"], "dev"
        )
        assert challenge.knowledge_entry_id != bare.id
        assert challenge.answer
        if challenge.type != "multiple_choice":
            assert evaluate_answer(challenge, challenge.answer) == "pass"


def test_only_undocumented_entries_means_no_challenge(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "m.py").write_text("def f():\n    pass\n")
    gauntlet_dir = tmp_path / ".gauntlet"
    KnowledgeStore(gauntlet_dir).save(extract_from_directory(tmp_path))

    gate = precommit_gate.generate_challenge_for_files(gauntlet_dir, ["m.py"], "d")
    code = challenge_engine.main([str(gauntlet_dir)])

    assert gate is None
    assert code == 1
    assert "detail" in capsys.readouterr().out


def test_annotation_written_with_why_is_answerable(tmp_path: Path) -> None:
    annotations = tmp_path / "annotations"
    annotations.mkdir()
    (annotations / "a.yaml").write_text(
        "module: billing\nconcept: totals round down\nwhy: auditors require it\n"
    )

    [entry] = KnowledgeStore(tmp_path).load(include_annotations=True)

    assert entry.detail == "auditors require it"


def test_stats_count_curated_entries(tmp_path: Path) -> None:
    annotations = tmp_path / "annotations"
    annotations.mkdir()
    (annotations / "a.yaml").write_text("module: m\nconcept: c\ndetail: d\n")
    progress = ProgressTracker(tmp_path).get_or_create("dev")

    stats = progress_tracker._stats(tmp_path, progress)

    assert stats["retention"]["untested"] == 1


def _answer(entry_id: str, challenge_id: str) -> AnswerRecord:
    return AnswerRecord.from_dict(
        {
            "challenge_id": challenge_id,
            "knowledge_entry_id": entry_id,
            "challenge_type": "trace",
            "category": "architecture",
            "difficulty": 1,
            "result": "pass",
            "answered_at": "",
        }
    )


def test_extractor_moves_progress_onto_the_new_ids(project: Path) -> None:
    (project / "pkg" / "solo.py").write_text(
        'class C:\n    def only(self):\n        """Documented."""\n'
    )
    gauntlet_dir = project / ".gauntlet"
    tracker = ProgressTracker(gauntlet_dir)
    progress = tracker.get_or_create("dev")
    unique, shared = _legacy_id("solo", "only"), _legacy_id("mod", "run")
    tracker.record_answer(progress, _answer(unique, "c1"))
    tracker.record_answer(progress, _answer(shared, "c2"))

    assert extractor.main([str(project), "--output", str(gauntlet_dir)]) == 0

    moved = tracker.get_or_create("dev")
    new_id = next(
        e.id for e in KnowledgeStore(gauntlet_dir).load() if e.concept == "C.only"
    )
    ids = [r.knowledge_entry_id for r in moved.history]
    # Two methods once shared one id, so that record cannot be attributed.
    assert ids == [new_id, shared]
    assert set(moved.last_seen) == {new_id, shared}
    assert json.loads((gauntlet_dir / "knowledge.json").read_text())
