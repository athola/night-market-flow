"""Tests for running notify.py as a program, which is what /herald:notify does.

``alert`` answers True when any channel worked. A person who asked for an
issue and a chat message has to hear that one of them did not go out, so
the program reports each channel and fails when either did.
"""

from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import MagicMock, patch

import notify
import pytest
from notify import WEBHOOK_ENV, main

HOOK = "https://hooks.example.com/services/T0/B0/secret"


@pytest.fixture
def issue(monkeypatch: pytest.MonkeyPatch) -> Iterator[MagicMock]:
    """Stand in for the GitHub half, with no webhook configured."""
    monkeypatch.delenv(WEBHOOK_ENV, raising=False)
    with patch.object(notify, "create_github_alert", return_value=True) as sent:
        yield sent


@pytest.fixture
def webhook(monkeypatch: pytest.MonkeyPatch) -> Iterator[MagicMock]:
    monkeypatch.setenv(WEBHOOK_ENV, HOOK)
    with patch.object(notify, "send_webhook", return_value=True) as sent:
        yield sent


def test_an_event_files_an_issue(issue: MagicMock) -> None:
    code = main(
        ["crash", "--detail", "Worker died", "--source", "ci", "--item-id", "w-1"]
    )
    assert code == 0
    sent = issue.call_args.kwargs
    assert sent["title"] == "[ci] crash - w-1"
    assert "Worker died" in sent["body"]


def test_the_webhook_is_read_from_the_environment(
    issue: MagicMock, webhook: MagicMock
) -> None:
    assert main(["completion", "--webhook-format", "slack"]) == 0
    assert issue.call_count == 1
    assert webhook.call_args.kwargs["url"] == HOOK
    assert webhook.call_args.kwargs["webhook_format"] == "slack"


def test_no_issue_sends_only_the_webhook(issue: MagicMock, webhook: MagicMock) -> None:
    assert main(["completion", "--no-issue"]) == 0
    assert webhook.call_count == 1
    assert not issue.called


@pytest.mark.parametrize("broken", ["GitHub issue", "webhook"])
def test_one_failed_channel_fails_the_run(
    issue: MagicMock,
    webhook: MagicMock,
    capsys: pytest.CaptureFixture[str],
    broken: str,
) -> None:
    {"GitHub issue": issue, "webhook": webhook}[broken].return_value = False
    assert main(["crash"]) == 1
    assert issue.called and webhook.called
    assert f"{broken}: failed" in capsys.readouterr().out


def test_nowhere_to_send_is_refused(issue: MagicMock) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["crash", "--no-issue"])
    assert stopped.value.code == 2
    assert not issue.called


def test_a_dry_run_shows_the_alert_and_sends_nothing(
    issue: MagicMock, webhook: MagicMock, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["rate_limit", "--detail", "Quota spent", "--dry-run"]) == 0
    assert not issue.called and not webhook.called
    shown = capsys.readouterr().out
    assert "[herald] rate_limit" in shown and "Quota spent" in shown
    # The path of a webhook address is its password.
    assert "hooks.example.com" in shown and "secret" not in shown


def test_an_unknown_event_is_refused(issue: MagicMock) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["sunrise"])
    assert stopped.value.code == 2
