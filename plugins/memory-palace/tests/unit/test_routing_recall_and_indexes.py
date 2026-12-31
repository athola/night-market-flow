"""Queue routing, recall flags, index builds and review-chamber search."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from memory_palace.corpus.index_analytics import corpus_stats
from memory_palace.corpus.keyword_index import KeywordIndexer
from memory_palace.corpus.query_templates import QueryTemplateManager
from memory_palace.palace_manager import MemoryPalaceManager
from memory_palace.project_palace.entry import ReviewEntry
from memory_palace.project_palace.manager import ProjectPalaceManager

HOOKS = Path(__file__).resolve().parents[2] / "hooks"
if str(HOOKS) not in sys.path:
    sys.path.insert(0, str(HOOKS))

import _recall  # noqa: E402 - sys.path adjusted above


def _manager(tmp_path: Path) -> MemoryPalaceManager:
    return MemoryPalaceManager(str(tmp_path / "s.json"), str(tmp_path / "palaces"))


def _queue(tmp_path: Path, *entries: object) -> Path:
    queue = tmp_path / "queue.jsonl"
    queue.write_text("".join(json.dumps(e) + "\n" for e in entries))
    return queue


def _queued(query: str, *domains: str) -> dict:
    return {
        "query": query,
        "intake_payload": {"domain_alignment": {"matched_domains": list(domains)}},
    }


@pytest.mark.parametrize(
    "entry",
    [
        _queued("best python asyncio patterns", "python"),
        _queued("best python asyncio patterns"),
    ],
    ids=["matched-domain", "query-word"],
)
def test_queued_query_is_routed_to_the_palace_of_its_domain(
    tmp_path: Path, entry: dict
) -> None:
    """The first word of a query is not its domain."""
    manager = _manager(tmp_path)
    palace = manager.create_palace("Py", "python")

    result = manager.sync_from_queue(str(_queue(tmp_path, entry)), auto_create=True)

    assert result["palaces_updated"] == [palace["id"]]
    assert result["palaces_created"] == []


def test_auto_create_names_a_palace_only_after_a_matched_domain(
    tmp_path: Path,
) -> None:
    """A query with no domain stays queued."""
    manager = _manager(tmp_path)
    queue = _queue(
        tmp_path,
        _queued("best rust lifetimes", "rust"),
        _queued("how do magnets work"),
    )

    result = manager.sync_from_queue(str(queue), auto_create=True)

    assert result["palaces_created"] == ["rust"]
    assert result["skipped"] == 1
    assert "magnets" in queue.read_text()


def test_queue_line_that_is_not_an_object_does_not_stop_the_sync(
    tmp_path: Path,
) -> None:
    """The bad line is dropped like any other malformed line."""
    manager = _manager(tmp_path)
    manager.create_palace("Py", "python")
    queue = _queue(tmp_path, [1], _queued("python gil", "python"))

    result = manager.sync_from_queue(str(queue))

    assert result["processed"] == 1
    assert queue.read_text() == ""


def test_import_skips_bundle_items_that_are_not_palaces(tmp_path: Path) -> None:
    """A missing id is counted as skipped."""
    bundle = tmp_path / "bundle.json"
    bundle.write_text(json.dumps({"palaces": [{"name": "x"}, [1], {"id": 7}]}))

    result = _manager(tmp_path).import_state(str(bundle))

    assert result == {"imported": 0, "skipped": 3}


def test_recall_flags_only_the_unit_whose_files_moved(tmp_path: Path) -> None:
    """Units share a thread and differ by type."""
    (tmp_path / "a.py").write_text("v2")
    changed = {
        "thread": "t",
        "type": "decision",
        "state": "d",
        "file_digests": {"a.py": "0" * 64},
    }
    unchanged = {"thread": "t", "type": "next", "state": "n"}

    flags = _recall._changed_dependencies([changed, unchanged], tmp_path)

    assert "STALE SIGNAL" in _recall._render([(changed, 1.0)], False, flags)
    assert "STALE SIGNAL" not in _recall._render([(unchanged, 1.0)], False, flags)


def _corpus(tmp_path: Path) -> Path:
    corpus = tmp_path / "corpus"
    (corpus / "sub").mkdir(parents=True)
    (corpus / "sub" / "deep.md").write_text(
        "---\ntitle: breaker\nqueries: [how to break a circuit]\n---\nbody"
    )
    return corpus


def test_nested_note_has_one_id_in_both_indexes(tmp_path: Path) -> None:
    """Unified lookup merges hits by id."""
    corpus = _corpus(tmp_path)
    keywords = KeywordIndexer(str(corpus), str(tmp_path / "idx"))
    queries = QueryTemplateManager(str(corpus), str(tmp_path / "idx"))

    keywords.build_index()
    queries.build_index()

    assert list(keywords.index["entries"]) == ["sub/deep"]
    assert list(queries.index["entries"]) == ["sub/deep"]


@pytest.mark.parametrize("builder", [KeywordIndexer, QueryTemplateManager])
def test_unreadable_note_does_not_abort_the_index_build(
    tmp_path: Path, builder: type
) -> None:
    """One file that is not UTF-8 is left out."""
    corpus = _corpus(tmp_path)
    (corpus / "bad.md").write_bytes(b"\xff\xfe junk")
    index = builder(str(corpus), str(tmp_path / "idx"))

    index.build_index()

    assert list(index.index["entries"]) == ["sub/deep"]


def test_stats_read_a_hand_edited_score_as_zero() -> None:
    """Analytics survives text where a number belongs."""
    stats = corpus_stats({"entries": {"k": {"importance_score": "high"}}})

    assert stats.by_importance_bucket == {"0-25": 1}


def test_semantic_search_is_scoped_to_the_palace_searched(tmp_path: Path) -> None:
    """A second palace is not scored against the first one's index."""
    manager = ProjectPalaceManager(str(tmp_path / "s.json"), str(tmp_path / "p"))
    ids = []
    for repo, count in (("o/a", 60), ("o/b", 1)):
        palace = manager.get_or_create_project_palace(repo)
        ids.append(palace["id"])
        for number in range(count):
            manager.add_review_entry(
                palace["id"],
                ReviewEntry(
                    source_pr="#1",
                    title=f"alpha cache {repo} {number}",
                    room_type="decisions",
                    content={"decision": "alpha cache"},
                ),
            )

    manager.search_review_chamber(ids[0], "alpha cache", semantic=True)

    assert len(manager.search_review_chamber(ids[1], "alpha cache", semantic=True)) == 1
