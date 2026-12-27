"""Read the JSON result a headless coding CLI prints about its own run.

An exit code says the process ended. ``agy -p`` and ``claude -p`` both
exit 0 and report success when a tool they needed was refused, and name
the refusal only inside this envelope. The two dialects are read here
into one shape. Nothing in this module spawns a process.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Reading:
    """What an envelope says, in terms that do not depend on the CLI."""

    answer: str
    #: Why the run did not complete, or None when the CLI says it did.
    #: None is not evidence that the work was done.
    failure: str | None = None
    #: Tools refused during the run. Empty is not evidence either: agy
    #: leaves out an action its own deny rules blocked.
    denied: tuple[str, ...] = ()
    session_id: str | None = None
    tokens: int | None = None


def _names(entries: Any, *keys: str) -> tuple[str, ...]:
    """Name each refused tool once, by the first key an entry carries."""
    if not isinstance(entries, list):
        return ()
    named = (
        next((str(entry[key]) for key in keys if entry.get(key)), "unnamed tool")
        for entry in entries
        if isinstance(entry, dict)
    )
    return tuple(dict.fromkeys(named))


def _read_agy(payload: dict[str, Any]) -> Reading:
    status = payload.get("status")
    failure = None
    if status != "SUCCESS":
        failure = str(payload.get("error") or f"agy ended with status {status}")
    return Reading(
        answer=str(payload.get("response") or ""),
        failure=failure,
        denied=_names(payload.get("denied_actions"), "display_name", "action"),
        session_id=payload.get("conversation_id") or None,
        tokens=(payload.get("usage") or {}).get("total_tokens"),
    )


_CLAUDE_TOKEN_FIELDS = (
    "input_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
    "output_tokens",
)


def _read_claude(payload: dict[str, Any]) -> Reading:
    # An API error sets is_error and can leave subtype at "success".
    subtype = payload.get("subtype")
    answer = str(payload.get("result") or "")
    failure = None
    if payload.get("is_error") or subtype != "success":
        failure = answer or f"claude ended with subtype {subtype}"
    usage = payload.get("usage") or {}
    return Reading(
        answer=answer,
        failure=failure,
        denied=_names(payload.get("permission_denials"), "tool_name"),
        session_id=payload.get("session_id") or None,
        tokens=sum(usage.get(name) or 0 for name in _CLAUDE_TOKEN_FIELDS),
    )


_READERS: dict[str, Callable[[dict[str, Any]], Reading]] = {
    "agy": _read_agy,
    "claude": _read_claude,
}

#: Values ``ServiceConfig.envelope`` accepts.
ENVELOPE_KINDS = frozenset(_READERS)


def read_envelope(kind: str, stdout: str) -> Reading:
    """Read ``stdout`` as the named CLI's result envelope.

    Output that is not one is a failure that keeps the text. A cut or
    absent envelope is a run that never reported, and reading it as an
    answer is how a killed process passes for a finished one.

    The result may be preceded by other lines, since a hook's warning can
    share the stream. Only the last line is tried then: JSON further up may
    be quoted text, and a cut result must not be replaced by it.
    """
    payload = None
    for candidate in (stdout, stdout.strip().rpartition("\n")[2]):
        try:
            payload = json.loads(candidate)
            break
        except ValueError:
            continue
    if not isinstance(payload, dict):
        return Reading(answer=stdout, failure="the CLI printed no readable JSON result")
    return _READERS[kind](payload)
