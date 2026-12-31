"""A tracked local doc belongs to the user. Curation must not rewrite it."""

from __future__ import annotations

from pathlib import Path

from memory_palace.corpus.capture_review import record_triage
from memory_palace.corpus.index_promoter import (
    propose_orphan_prunes,
    propose_promotions,
)

TEXT = "---\nstatus: pending_review\n---\n# My own notes\n"


def test_curation_passes_leave_a_local_doc_as_it_was(tmp_path: Path) -> None:
    """The doc even carries the field that marks an undecided capture."""
    doc = tmp_path / "project" / "docs" / "guide.md"
    doc.parent.mkdir(parents=True)
    doc.write_text(TEXT)
    root = tmp_path / "root"
    (root / "data" / "staging").mkdir(parents=True)
    index = {
        "entries": {
            str(doc): {
                "stored_at": str(doc),
                "path": str(doc),
                "routing_type": "local",
                "importance_score": 0,
                "content_hash": "xxh:1",
            }
        },
        "hashes": {"xxh:1": str(doc)},
    }

    assert propose_promotions(index, root) == []
    assert propose_orphan_prunes(index, root) == []
    record_triage(index, root)

    assert doc.read_text() == TEXT
