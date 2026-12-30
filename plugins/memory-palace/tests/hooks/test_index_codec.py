"""The capture index is written fast and stays readable as YAML."""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import shared.deduplication as dedup

PLAIN = {
    "entries": {"https://e.org/a?b=c#d": {"title": 'T: "q" \U0001f600\n\t', "n": 5}},
    "hashes": {"sha256:01": "data/staging/a.md"},
}
AWKWARD = {
    "a key longer than YAML allows inline": {"https://e.org/" + "a" * 1100: {"n": 1}},
    "a control character YAML rejects": {"https://e.org/": {"title": "x\x7fy\x9f"}},
    "a next-line character YAML folds": {"https://e.org/": {"title": "x\x85y"}},
    "line and paragraph separators YAML folds": {
        "https://e.org/\u2028": {"title": "x\u2028y\u2029z"}
    },
    "a byte-order mark and noncharacters": {
        "https://e.org/": {"title": "\ufeffx\ufffe\uffff"}
    },
    "a date, which JSON has no type for": {
        "https://e.org/": {"at": dt.date(2026, 7, 2)}
    },
    "a key that is not text": {404: {"n": 1}},
}


@pytest.mark.unit
def test_an_ordinary_index_is_written_as_json() -> None:
    """Parsing and dumping YAML took 0.25 s of CPU on 1443 entries, JSON 0.02 s."""
    assert json.loads(dedup._dump_index(PLAIN)) == PLAIN


@pytest.mark.unit
@pytest.mark.parametrize("entries", [PLAIN["entries"], *AWKWARD.values()])
def test_every_index_reads_back_whole_here_and_in_a_yaml_reader(entries: dict) -> None:
    """The corpus scripts read this file with ``yaml.safe_load``."""
    index = {"entries": entries, "hashes": {}}
    text = dedup._dump_index(index)
    assert yaml.safe_load(text) == index
    assert dedup._parse_index(text) == index


@pytest.mark.unit
@pytest.mark.parametrize(
    "body", ["entries: {}\nhashes: {}\n", "{entries: {}, hashes: {}}"]
)
def test_an_index_written_as_yaml_still_loads(body: str) -> None:
    assert dedup._parse_index(body) == {"entries": {}, "hashes": {}}


@pytest.mark.unit
def test_a_cut_off_json_index_is_reported_as_corrupt() -> None:
    """The loader sets a file aside on ``YAMLError``, so that is what it needs."""
    with pytest.raises(yaml.YAMLError):
        dedup._parse_index(dedup._dump_index(PLAIN)[:-10])


@pytest.mark.unit
@pytest.mark.parametrize("key", ["https://e.org/", "https://e.org/" + "a" * 1100])
def test_half_an_emoji_is_replaced_so_every_reader_can_open_the_index(key: str) -> None:
    """A title cut mid-emoji holds a lone surrogate, which libyaml rejects."""
    text = dedup._dump_index({"entries": {key: {"title": "cut \ud83d"}}, "hashes": {}})
    text.encode("utf-8")
    assert yaml.load(text, Loader=yaml.CSafeLoader)["entries"][key] == {
        "title": "cut \ufffd"
    }


@pytest.mark.parametrize("length", [150, 200, 499, 1200])
@pytest.mark.parametrize("character", ["\u6f22", "\x7f", "a"])
def test_a_long_key_reads_back_in_a_yaml_reader(character: str, length: int) -> None:
    """YAML counts an inline key as written, where one character can take six."""
    index = {"entries": {character * length: {"title": "t"}}}

    text = dedup._dump_index(index)

    assert yaml.safe_load(text) == index
    assert dedup._parse_index(text) == index


@pytest.fixture
def index_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "memory-palace-index.yaml"
    monkeypatch.setattr(dedup, "_get_index_path", lambda: path)
    monkeypatch.setattr(dedup, "_index_cache", None)
    monkeypatch.setattr(dedup, "_index_load_failed", False)
    return path


@pytest.mark.unit
def test_the_index_is_read_as_utf8_whatever_the_locale(index_file: Path) -> None:
    """Python 3.9 to 3.14 opens text in the locale's encoding by default."""
    index_file.write_text(dedup._dump_index(PLAIN), encoding="utf-8")
    code = (
        "import json, pathlib, sys; sys.path.insert(0, sys.argv[1]);"
        "import shared.deduplication as d;"
        "d._get_index_path = lambda: pathlib.Path(sys.argv[2]);"
        "print(json.dumps(d._load_index()))"
    )
    hooks = Path(dedup.__file__).resolve().parents[1]
    done = subprocess.run(
        [sys.executable, "-X", "utf8=0", "-c", code, str(hooks), str(index_file)],
        env={**os.environ, "LC_ALL": "C", "PYTHONCOERCECLOCALE": "0"},
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(done.stdout) == PLAIN


@pytest.mark.unit
def test_an_index_that_is_not_utf8_is_set_aside_on_the_next_capture(
    index_file: Path,
) -> None:
    original = "entries: {}\n# \u00e9\n".encode("cp1252")
    index_file.write_bytes(original)
    dedup.update_index("sha256:1", "a.md", 10, url="https://e.org/a")
    (aside,) = index_file.parent.glob("*.corrupt-*")
    assert aside.read_bytes() == original
    assert "https://e.org/a" in yaml.safe_load(index_file.read_text("utf-8"))["entries"]
