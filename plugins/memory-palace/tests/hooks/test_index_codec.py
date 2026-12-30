"""The capture index is written fast and stays readable as YAML."""

from __future__ import annotations

import datetime as dt
import json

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
