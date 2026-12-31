"""Recording what was decided about a captured page.

The capture hooks write ``status: pending_review`` and nothing ever
changed it: 400 of 400 captures on one machine said so, including those
the index had promoted. Two kinds of decision are kept apart. The index
drain sorts a capture (``triaged``, ``archived``). Only a person's
decision (``approved``) lets the interceptor serve its text to a session.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
import yaml

from memory_palace.capture_status import needs_review, read_status, set_status
from memory_palace.corpus import capture_review
from memory_palace.corpus._frontmatter import parse_entry_frontmatter
from memory_palace.corpus.capture_review import (
    adopt_captures,
    find_captures,
    propose_adoptions,
    record_triage,
)
from memory_palace.corpus.index_promoter import propose_orphan_prunes
from memory_palace.corpus.keyword_index import is_unreviewed

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hooks"))
from test_index_cli_reporting import _load_cli_module

from shared.deduplication import get_url_key
from shared.fetch_checks import detect_null_capture

_HELPERS = {
    "url_key": get_url_key,
    "null_reason": lambda text: detect_null_capture({}, text),
}


def _capture(root: Path, name: str, **fields: object) -> Path:
    """Write one capture the way the fetch hook does."""
    meta = {
        "created_at": "2026-12-27T10:00:00+00:00",
        "topic": f"Topic {name}",
        "status": "pending_review",
        "url": f"https://example.com/{name}",
        "content_hash": f"sha256:{name}",
        "auto_generated": True,
        **fields,
    }
    path = root / "data" / "staging" / f"webfetch-{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"---\n{yaml.safe_dump(meta, sort_keys=False)}---\n\nstatus: body text\n"
    )
    os.utime(path, (1_000_000, 1_000_000))
    return path


def _index(root: Path, entries: dict[str, dict]) -> Path:
    path = root / "hooks" / "memory-palace-index.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    hashes = {e["content_hash"]: e["stored_at"] for e in entries.values()}
    path.write_text(yaml.safe_dump({"entries": entries, "hashes": hashes}))
    return path


def _entry(name: str, **fields: object) -> dict:
    return {
        "content_hash": f"sha256:{name}",
        "stored_at": f"data/staging/webfetch-{name}.md",
        "last_updated": "2026-12-27T10:00:00+00:00",
        "routing_type": "pending",
        "url": f"https://example.com/{name}",
        **fields,
    }


class TestStatus:
    """Reading and writing the status line."""

    def test_only_the_frontmatter_status_changes(self, tmp_path: Path) -> None:
        """A ``status:`` line in the page text is not the status."""
        path = _capture(tmp_path, "a")
        before = path.read_text()

        assert set_status(path, "triaged", by="index-drain")

        after = path.read_text()
        meta = parse_entry_frontmatter(after)
        assert meta is not None
        assert (meta["status"], meta["reviewed_by"]) == ("triaged", "index-drain")
        assert after.endswith("---\n\nstatus: body text\n")
        assert before.split("\n---\n", 1)[1] == after.split("\n---\n", 1)[1]

    def test_the_age_the_queue_sorts_by_is_kept(self, tmp_path: Path) -> None:
        """prune_queue keeps the newest files, so a review must not renew one."""
        path = _capture(tmp_path, "a")
        set_status(path, "triaged", by="index-drain")
        assert path.stat().st_mtime == 1_000_000

    def test_a_second_decision_replaces_the_first(self, tmp_path: Path) -> None:
        """A person may overrule the drain, and one decision is on record."""
        path = _capture(tmp_path, "a")
        set_status(path, "triaged", by="index-drain")
        set_status(path, "approved", by="person")
        text = path.read_text()
        assert text.count("reviewed_by:") == 1
        assert text.count("reviewed_at:") == 1
        assert read_status(path) == "approved"

    def test_a_file_without_frontmatter_is_left_alone(self, tmp_path: Path) -> None:
        """It cannot hold a decision, so it still waits for one."""
        path = tmp_path / "webfetch-x.md"
        path.write_text("x")
        assert not set_status(path, "triaged", by="index-drain")
        assert path.read_text() == "x"
        assert needs_review(path)

    def test_an_unknown_status_is_refused(self, tmp_path: Path) -> None:
        """A made-up word would leave the capture neither waiting nor decided."""
        with pytest.raises(ValueError, match="finished"):
            set_status(_capture(tmp_path, "a"), "finished", by="person")


class TestWhoMayServe:
    """The interceptor serves only what ``is_unreviewed`` lets through."""

    @pytest.mark.parametrize("status", ["triaged", "archived", "rejected"])
    def test_nothing_but_approval_serves_a_capture(self, status: str) -> None:
        """Sorting by rule or rejecting never releases web text."""
        assert is_unreviewed({"status": status, "auto_generated": True})

    def test_approval_serves_it(self) -> None:
        """``auto_generated`` outranked every status, so approving did nothing."""
        assert not is_unreviewed({"status": "approved", "auto_generated": True})

    def test_a_rejected_note_is_withheld_whoever_wrote_it(self) -> None:
        """A rejection holds without the ``auto_generated`` mark."""
        assert is_unreviewed({"status": "rejected"})


class TestRecordTriage:
    """The drain writes its outcome into the capture files."""

    def test_the_file_repeats_what_the_index_decided(self, tmp_path: Path) -> None:
        """Kept, empty and held entries, and a second run that settles."""
        kept = _capture(tmp_path, "kept")
        empty = _capture(tmp_path, "empty")
        held = _capture(tmp_path, "held")
        index = {
            "entries": {
                "k": _entry("kept", routing_type="meta"),
                "e": _entry("empty", routing_type="archived"),
                "h": _entry("held"),
            }
        }
        assert record_triage(index, tmp_path) == {"triaged": 1, "archived": 1}
        assert [read_status(p) for p in (kept, empty, held)] == [
            "triaged",
            "archived",
            "pending_review",
        ]
        assert record_triage(index, tmp_path) == {}

    def test_a_persons_decision_is_never_overwritten(self, tmp_path: Path) -> None:
        """The index archived it after a person approved it."""
        path = _capture(tmp_path, "a", status="approved")
        index = {"entries": {"a": _entry("a", routing_type="archived")}}
        assert record_triage(index, tmp_path) == {}
        assert read_status(path) == "approved"

    def test_a_note_a_person_filed_is_not_touched(self, tmp_path: Path) -> None:
        """Only files with a capture prefix belong to the queue."""
        note = tmp_path / "data" / "staging" / "note.md"
        note.parent.mkdir(parents=True)
        note.write_text("---\nstatus: pending_review\n---\nx\n")
        index = {
            "entries": {
                "n": _entry("n", stored_at="data/staging/note.md", routing_type="meta")
            }
        }
        assert record_triage(index, tmp_path) == {}

    def test_a_file_pruned_midway_does_not_stop_the_rest(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A capture hook in another session prunes while the drain runs."""
        gone = _capture(tmp_path, "gone")
        kept = _capture(tmp_path, "kept")
        kept_index = {
            "entries": {
                "g": _entry("gone", routing_type="meta"),
                "k": _entry("kept", routing_type="meta"),
            }
        }

        def prune_first(path: Path) -> bool:
            gone.unlink(missing_ok=True)
            return needs_review(path)

        monkeypatch.setattr(capture_review, "needs_review", prune_first)
        assert record_triage(kept_index, tmp_path) == {"triaged": 1}
        assert read_status(kept) == "triaged"

    def test_a_path_outside_the_queue_is_not_written(self, tmp_path: Path) -> None:
        """An index row cannot point the writer at another directory."""
        root = tmp_path / "palace"
        outside = _capture(tmp_path / "other", "a")
        index = {
            "entries": {
                "a": _entry(
                    "a",
                    stored_at="../other/data/staging/webfetch-a.md",
                    routing_type="meta",
                )
            }
        }
        (root / "data" / "staging").mkdir(parents=True)
        assert record_triage(index, root) == {}
        assert read_status(outside) == "pending_review"


class TestAdopt:
    """Parallel fetches overwrote each other's index entries before 1.10.3."""

    def test_a_capture_the_index_lost_is_proposed(self, tmp_path: Path) -> None:
        """The row matches what the hook would have written."""
        _capture(tmp_path, "known")
        _capture(tmp_path, "lost")
        index = {"entries": {"k": _entry("known")}, "hashes": {}}

        (found,) = propose_adoptions(index, tmp_path, **_HELPERS).entries.values()

        assert found["url"] == "https://example.com/lost"
        assert found["stored_at"] == "data/staging/webfetch-lost.md"
        assert found["last_updated"] == "2026-12-27T10:00:00+00:00"
        assert found["routing_type"] == "pending"
        assert len(index["entries"]) == 1

    def test_a_newer_entry_for_the_same_page_wins(self, tmp_path: Path) -> None:
        """The older copy is archived in place, and the entry is kept."""
        old = _capture(tmp_path, "old", url="https://example.com/page")
        _capture(tmp_path, "new", url="https://example.com/page")
        entry = _entry("new", url="https://example.com/page")
        path = _index(tmp_path, {"https://example.com/page": entry})

        result = adopt_captures(path, tmp_path, backup_dir=tmp_path / "b", **_HELPERS)

        assert (result.entries, result.superseded) == ({}, [old])
        assert read_status(old) == "archived"
        saved = yaml.safe_load(path.read_text())["entries"]
        assert saved == {"https://example.com/page": entry}

    def test_adopting_writes_backs_up_and_settles(self, tmp_path: Path) -> None:
        """A second run finds nothing and leaves no second backup."""
        _capture(tmp_path, "known")
        _capture(tmp_path, "lost")
        path = _index(tmp_path, {"https://example.com/known": _entry("known")})

        result = adopt_captures(path, tmp_path, backup_dir=tmp_path / "b", **_HELPERS)

        saved = yaml.safe_load(path.read_text())
        assert len(result.entries) == 1
        assert "https://example.com/lost" in saved["entries"]
        assert saved["hashes"]["sha256:lost"] == "data/staging/webfetch-lost.md"
        assert len(list((tmp_path / "b").iterdir())) == 1
        again = adopt_captures(path, tmp_path, backup_dir=tmp_path / "b", **_HELPERS)
        assert (again.entries, again.superseded) == ({}, [])

    def test_a_newer_lost_capture_replaces_the_entry(self, tmp_path: Path) -> None:
        """The lowercase row goes, and the older file is archived."""
        old = _capture(tmp_path, "old", url="https://example.com/Page")
        _capture(
            tmp_path,
            "new",
            url="https://example.com/Page",
            created_at="2026-12-28T10:00:00+00:00",
        )
        # Keyed in lowercase, as entries before 1.10.1 were.
        path = _index(tmp_path, {"https://example.com/page": _entry("old")})

        adopt_captures(path, tmp_path, backup_dir=tmp_path / "b", **_HELPERS)

        (key,) = saved = yaml.safe_load(path.read_text())["entries"]
        assert key == "https://example.com/Page"
        assert saved[key]["stored_at"] == "data/staging/webfetch-new.md"
        assert read_status(old) == "archived"

    def test_a_redirect_notice_is_marked_empty(self, tmp_path: Path) -> None:
        """The drain archives it instead of ranking it by domain."""
        path = _capture(tmp_path, "gone")
        path.write_text(path.read_text() + "REDIRECT DETECTED: moved\n")
        (found,) = propose_adoptions(
            {"entries": {}}, tmp_path, **_HELPERS
        ).entries.values()
        assert found["null_capture"] == "redirect-notice"


def test_a_page_fetched_again_does_not_hide_the_pruned_queue(tmp_path: Path) -> None:
    """One refreshed row among 820 orphans made every prune refuse.

    Fetching known content again renews ``last_updated`` and keeps the old
    ``stored_at``. The file name still says when the capture was written.
    """
    live = "live-2026-12-27_21-30-13"
    entries = {live: _entry(live, last_updated="2026-12-27T21:30:13+00:00")}
    _capture(tmp_path, live)
    for day in range(10, 20):
        name = f"old-2026-12-{day}_01-02-03_ab12cd34"
        entries[name] = _entry(name, last_updated=f"2026-12-{day}T01:02:03+00:00")
    entries[name]["last_updated"] = "2026-12-30T12:05:48+00:00"

    assert len(propose_orphan_prunes({"entries": entries}, tmp_path)) == 10


class TestCommands:
    """The ``index`` commands over a palace in a temporary directory."""

    @pytest.fixture
    def cli(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        """Point the command line at the temporary palace."""
        monkeypatch.setenv("MEMORY_PALACE_DATA_DIR", str(tmp_path))
        return _load_cli_module().MemoryPalaceCLI()

    def test_promote_apply_marks_the_files(self, tmp_path: Path, cli) -> None:
        """The dry run leaves the file alone and ``--apply`` marks it."""
        path = _capture(tmp_path, "a")
        _index(tmp_path, {"a": _entry("a", null_capture="redirect-notice")})
        cli.index_promote()
        assert read_status(path) == "pending_review"
        cli.index_promote(apply=True)
        assert read_status(path) == "archived"

    def test_adopt_is_a_dry_run_by_default(self, tmp_path: Path, cli, capsys) -> None:
        """The index stays byte-identical until ``--apply``."""
        _capture(tmp_path, "a")
        index = _index(tmp_path, {})
        before = index.read_bytes()
        cli.index_adopt()
        assert index.read_bytes() == before
        assert "DRY RUN" in capsys.readouterr().out
        cli.index_adopt(apply=True)
        assert "example.com/a" in index.read_text()

    def test_review_lists_without_deciding(self, tmp_path: Path, cli, capsys) -> None:
        """Listing is read-only."""
        path = _capture(tmp_path, "a", status="triaged")
        _index(tmp_path, {"a": _entry("a", routing_type="meta", importance_score=90)})
        cli.index_review([], None)
        assert path.name in capsys.readouterr().out
        assert read_status(path) == "triaged"

    @pytest.mark.parametrize("command", ["review", "report", "promote"])
    def test_page_text_cannot_redraw_the_listing(
        self, tmp_path: Path, cli, capsys, command: str
    ) -> None:
        """A page chooses its title, and a person approves from this list.

        A carriage return or an escape sequence in a title could overwrite
        the file name above it with another one.
        """
        _capture(tmp_path, "a")
        evil = "Fine\r\x1b[1A\x1b[2Kother.md\u202e\nfake row"
        entry = _entry("a", title=evil, url=f"https://arxiv.org/{evil}")
        _index(tmp_path, {f"https://arxiv.org/{evil}": entry})
        if command == "review":
            cli.index_review([], None)
        else:
            getattr(cli, f"index_{command}")()
        out = capsys.readouterr().out
        assert "other.md" in out
        assert not set(out) & {"\r", "\x1b", "\u202e"}
        assert "\nfake row" not in out

    def test_a_person_approves_a_named_file(self, tmp_path: Path, cli) -> None:
        """The file records that a person decided."""
        path = _capture(tmp_path, "a", status="triaged")
        assert cli.index_review([path.name], "approved")
        meta = parse_entry_frontmatter(path.read_text())
        assert meta is not None
        assert (meta["status"], meta["reviewed_by"]) == ("approved", "person")

    def test_one_unknown_name_decides_nothing(
        self, tmp_path: Path, cli, capsys
    ) -> None:
        """A half-applied list would be hard to notice."""
        path = _capture(tmp_path, "a")
        assert not cli.index_review([path.name, "../webfetch-b.md"], "approved")
        assert read_status(path) == "pending_review"
        assert "../webfetch-b.md" in "".join(capsys.readouterr())

    def test_a_decision_needs_a_file(self, tmp_path: Path, cli) -> None:
        """There is no approve-everything: approval lets text reach a session."""
        path = _capture(tmp_path, "a")
        assert not cli.index_review([], "approved")
        assert read_status(path) == "pending_review"


def test_find_captures_leaves_filed_notes_out(tmp_path: Path) -> None:
    capture = _capture(tmp_path, "a")
    (capture.parent / "note.md").write_text("x")
    assert find_captures(tmp_path) == [capture]
