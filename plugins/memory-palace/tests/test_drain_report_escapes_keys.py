"""The commit-time drain report prints index keys, which are page URLs."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check_capture_index_drained.py"


def test_a_key_cannot_redraw_the_report(capsys: pytest.CaptureFixture[str]) -> None:
    """It is printed to the terminal on every commit."""
    spec = importlib.util.spec_from_file_location("drain_report", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    module._report(Path("index.yaml"), ["https://example.com/a\x1b[1A\x1b[2K\rx"])

    err = capsys.readouterr().err
    assert "example.com/a" in err
    assert not set(err) & {"\x1b", "\r"}
