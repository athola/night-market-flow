"""A save replaces the file in one rename, so a crash cannot truncate it.

``write_text`` empties the file before it writes. A process killed in
between leaves an empty knowledge base, or answer history that cannot be
read back.
"""

from __future__ import annotations

import os
from pathlib import Path

from gauntlet.knowledge_store import KnowledgeStore
from gauntlet.progress import ProgressTracker


def _hold(path: Path) -> Path:
    """Give the current file a second name, which only a rename leaves alone."""
    held = path.with_name("held")
    os.link(path, held)
    return held


def test_saving_the_knowledge_base_does_not_write_over_it(tmp_path: Path) -> None:
    store = KnowledgeStore(tmp_path)
    store.save([])
    path = tmp_path / "knowledge.json"
    path.write_text("earlier")
    held = _hold(path)
    store.save([])
    assert held.read_text() == "earlier"
    assert path.read_text() == "[]"


def test_saving_progress_does_not_write_over_it(tmp_path: Path) -> None:
    tracker = ProgressTracker(tmp_path)
    progress = tracker.get_or_create("dev")
    tracker.save(progress)
    (path,) = (tmp_path / "progress").glob("*.json")
    path.write_text("earlier")
    held = _hold(path)
    tracker.save(progress)
    assert held.read_text() == "earlier"
    assert '"dev"' in path.read_text()
