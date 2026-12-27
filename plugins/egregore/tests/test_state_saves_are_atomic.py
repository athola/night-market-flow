"""A save replaces the file in one rename, so a killed run cannot truncate it.

``load_patterns`` reads a broken file as no patterns, so a truncated write
would lose everything learned and say nothing.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from config import EgregoreConfig, save_config
from learning import save_patterns


@pytest.mark.parametrize(
    "save",
    [lambda path: save_config(EgregoreConfig(), path), lambda p: save_patterns([], p)],
    ids=["config", "patterns"],
)
def test_a_save_does_not_write_over_the_file(tmp_path: Path, save) -> None:
    path = tmp_path / "state.json"
    path.write_text("earlier")
    held = tmp_path / "held"
    os.link(path, held)
    save(path)
    assert held.read_text() == "earlier"
    assert path.read_text() not in ("", "earlier")
