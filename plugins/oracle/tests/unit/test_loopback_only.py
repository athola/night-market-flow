"""ADR-0009 prohibits binding the daemon to a routable address."""

from __future__ import annotations

import sys

import pytest

from oracle import daemon


@pytest.mark.parametrize(
    "host",
    ["0.0.0.0", "192.168.1.10", ""],  # noqa: S104 - refused, never bound  # nosec B104
)
def test_routable_bind_address_is_refused(
    host: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The daemon has no authentication."""
    monkeypatch.setattr(sys, "argv", ["daemon.py", "--host", host])

    with pytest.raises(SystemExit):
        daemon._parse_args()


def test_loopback_bind_address_is_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    """The lifecycle hook passes it explicitly."""
    monkeypatch.setattr(sys, "argv", ["daemon.py", "--host", "127.0.0.1"])

    assert daemon._parse_args().host == "127.0.0.1"
