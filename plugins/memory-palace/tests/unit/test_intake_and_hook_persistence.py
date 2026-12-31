"""Intake output roots, doc indexing, session journeys and a fresh data root."""

from __future__ import annotations

import io
import json
import shutil
import sys
from pathlib import Path

import pytest

from memory_palace.knowledge_graph import KnowledgeGraph

PLUGIN = Path(__file__).resolve().parents[2]
for extra in (PLUGIN / "hooks", PLUGIN / "scripts"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import check_capture_index_drained  # noqa: E402 - sys.path adjusted above
import intake_cli  # noqa: E402 - sys.path adjusted above
import local_doc_processor  # noqa: E402 - sys.path adjusted above
import session_lifecycle  # noqa: E402 - sys.path adjusted above

from shared import deduplication  # noqa: E402 - sys.path adjusted above
from shared.graph_entity import try_register_graph_entity  # noqa: E402 - needs the path set above

CONTENT = (
    "# Zebra cache eviction\n\nThe zebra cache evicts the stripe that was "
    "read least recently, and a stripe pinned by a reader is never evicted.\n"
)


def _candidate(tmp_path: Path, **overrides: object) -> Path:
    data = {
        "source": {"type": "web", "identifier": "https://example.test/zebra"},
        "summary": {"title": "Zebra cache eviction", "tags": ["zebra", "eviction"]},
        "content": CONTENT,
        **overrides,
    }
    path = tmp_path / "candidate.json"
    path.write_text(json.dumps(data))
    return path


@pytest.fixture
def installed_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the CLI at a copy of the plugin laid out as an install."""
    monkeypatch.delenv("MEMORY_PALACE_DATA_DIR", raising=False)
    monkeypatch.delenv("CLAUDE_PLUGIN_DATA", raising=False)
    root = tmp_path / "plugins" / "cache" / "mkt" / "memory-palace" / "2.0.0"
    shutil.copytree(
        PLUGIN / "skills" / "knowledge-intake", root / "skills" / "knowledge-intake"
    )
    monkeypatch.setattr(intake_cli, "PLUGIN_ROOT", root)
    monkeypatch.setattr(
        intake_cli,
        "PROMPT_TEMPLATE_DIR",
        root / "skills" / "knowledge-intake" / "prompts",
    )
    return tmp_path / "plugins"


def test_installed_intake_writes_only_to_the_data_folder(
    tmp_path: Path, installed_cli: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A version folder is abandoned at the next update."""
    args = ["--candidate", str(_candidate(tmp_path)), "--auto-accept", "--dual-output"]
    shipped = set((installed_cli / "cache").rglob("*"))

    intake_cli.main(args)
    capsys.readouterr()
    intake_cli.main(args)

    assert set((installed_cli / "cache").rglob("*")) == shipped
    data = installed_cli / "data" / "memory-palace-mkt"
    assert (data / "data" / "staging" / "zebra-cache-eviction.md").is_file()
    assert (data / "docs" / "curation-log.md").is_file()
    assert "Redundancy: novel" not in capsys.readouterr().out


def test_second_candidate_with_the_same_title_keeps_the_first(tmp_path: Path) -> None:
    """The slug is taken, so the next entry gets a suffix."""
    out = tmp_path / "out"
    for body in (CONTENT, "# Other\n\nA wholly unrelated note about tide tables."):
        intake_cli.main(
            [
                "--candidate",
                str(_candidate(tmp_path, content=body)),
                "--output-root",
                str(out),
                "--auto-accept",
            ]
        )

    staging = out / "data" / "staging"
    assert "stripe" in (staging / "zebra-cache-eviction.md").read_text()
    assert "tide" in (staging / "zebra-cache-eviction-2.md").read_text()


def test_candidate_without_a_title_is_refused(tmp_path: Path) -> None:
    """An invented title would file unrelated notes under one name."""
    with pytest.raises(ValueError, match="title"):
        intake_cli.load_candidate(_candidate(tmp_path, summary={}))


@pytest.fixture
def capture_index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        deduplication, "_get_index_path", lambda: tmp_path / "index.yaml"
    )
    monkeypatch.setattr(deduplication, "_index_cache", None)
    monkeypatch.setattr(deduplication, "_index_mtime", 0)


def _read_doc(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], text: str
) -> str:
    payload = {
        "tool_name": "Read",
        "tool_input": {"file_path": "/srv/proj/docs/guide.md"},
        "tool_response": {"type": "text", "file": {"content": text}},
    }
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    with pytest.raises(SystemExit):
        local_doc_processor.main()
    return capsys.readouterr().out


def test_a_local_doc_is_announced_once_per_version(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    capture_index: None,
) -> None:
    """New, then silent, then changed, then silent."""
    monkeypatch.setenv("MEMORY_PALACE_DATA_DIR", str(tmp_path))

    outputs = [
        _read_doc(monkeypatch, capsys, text)
        for text in (CONTENT, CONTENT, CONTENT + "More.\n", CONTENT + "More.\n")
    ]

    assert "Reading local knowledge doc" in outputs[0]
    assert outputs[1] == ""
    assert "has changed" in outputs[2]
    assert outputs[3] == ""
    assert check_capture_index_drained.pending_keys(deduplication._load_index()) == []


def test_one_session_records_one_journey(tmp_path: Path) -> None:
    """Stop fires after every turn."""
    KnowledgeGraph(str(tmp_path / "knowledge_graph.db")).close()

    for _turn in range(3):
        session_lifecycle._try_record_journey_completion(tmp_path, "abc123", ["Read"])

    graph = KnowledgeGraph(str(tmp_path / "knowledge_graph.db"))
    try:
        count = graph._conn.execute("SELECT COUNT(*) FROM journeys").fetchone()[0]
    finally:
        graph.close()
    assert count == 1


def test_first_registration_creates_the_palaces_folder(tmp_path: Path) -> None:
    """No hook and no setup script creates it beforehand."""
    palaces = tmp_path / "data" / "palaces"

    try_register_graph_entity(palaces, "web_1", "n", "web_page", source="t")

    graph = KnowledgeGraph(str(palaces / "knowledge_graph.db"))
    try:
        assert graph.get_entity("web_1") is not None
    finally:
        graph.close()
