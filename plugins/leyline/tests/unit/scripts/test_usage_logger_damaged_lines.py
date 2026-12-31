"""Damaged usage-log lines are skipped and reported."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from leyline.usage_logger import UsageEvent, UsageLogger

READERS = ["get_recent_operations", "get_recent_errors", "get_session_operations"]


@pytest.fixture
def usage(tmp_path: Path) -> UsageLogger:
    log = UsageLogger(service="svc", storage_dir=tmp_path)
    log.log_usage(UsageEvent("before", success=False))
    return log


@pytest.mark.parametrize("reader", READERS)
def test_damaged_lines_are_counted_and_good_ones_kept(
    usage: UsageLogger, caplog: pytest.LogCaptureFixture, reader: str
) -> None:
    with open(usage.log_file, "ab") as f:
        f.write(b'{"operation": "cut off\n[1, 2]\n\xff\xfe\n\n')
    usage.log_usage(UsageEvent("after", success=False))

    with caplog.at_level(logging.WARNING, logger="leyline.usage_logger"):
        found = getattr(usage, reader)()

    assert sorted(e["operation"] for e in found) == ["after", "before"]
    (warning,) = [r.getMessage() for r in caplog.records]
    assert warning == f"Skipped 3 damaged line(s) in {usage.log_file}"


@pytest.mark.parametrize("reader", READERS)
def test_a_clean_log_gives_no_warning(
    usage: UsageLogger, caplog: pytest.LogCaptureFixture, reader: str
) -> None:
    with caplog.at_level(logging.WARNING, logger="leyline.usage_logger"):
        assert len(getattr(usage, reader)()) == 1
    assert not caplog.records
