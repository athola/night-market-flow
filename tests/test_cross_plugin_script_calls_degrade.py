"""A shipped doc that runs another plugin's script says what to do without it.

leyline's ``sibling_plugins.py`` finds the other plugin in a checkout and in
an install, and exits 3 with "<plugin> is not installed" when it is absent.
ADR-0001 asks every cross-plugin integration to degrade, so the text near
each such call says what to do on that message.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CALL = re.compile(r"sibling_plugins\.py\"\s+(?:\\\s+)?([a-z-]+)\s+scripts/")
LINES_BEFORE, LINES_AFTER = 8, 25


def _docs() -> list[Path]:
    kinds = ("skills", "commands", "agents")
    plugins = REPO_ROOT / "plugins"
    return sorted(p for kind in kinds for p in plugins.glob(f"*/{kind}/**/*.md"))


def _calls_without_fallback() -> tuple[int, list[str]]:
    found, missing = 0, []
    for doc in _docs():
        text = doc.read_text(encoding="utf-8")
        lines = text.splitlines()
        for match in CALL.finditer(text):
            found += 1
            number = text[: match.start()].count("\n")
            window = " ".join(
                " ".join(
                    lines[max(0, number - LINES_BEFORE) : number + LINES_AFTER]
                ).split()
            )
            if f"{match.group(1)} is not installed" not in window:
                rel = doc.relative_to(REPO_ROOT).as_posix()
                missing.append(f"{rel}:{number + 1}")
    return found, missing


def test_every_cross_plugin_script_call_states_its_fallback() -> None:
    found, missing = _calls_without_fallback()
    assert found, "no cross-plugin calls found; the sweep is vacuous"
    assert missing == []


def test_no_cross_plugin_call_hides_the_message_its_fallback_reads() -> None:
    """``2>/dev/null`` drops "<plugin> is not installed" with the rest."""
    command = re.compile(CALL.pattern + r"(?:[^\n]*\\\n)*[^\n]*")
    assert [
        doc.relative_to(REPO_ROOT).as_posix()
        for doc in _docs()
        for match in command.finditer(doc.read_text(encoding="utf-8"))
        if "2>/dev/null" in match.group()
    ] == []


CD_CALL = re.compile(r'cd "\$([A-Z_]+)" && python3? -m scripts\.')
GUARD_WINDOW = 4


def test_every_located_plugin_call_is_guarded_against_an_empty_path() -> None:
    """``cd "$CONJURE" && python3 -m scripts.x`` with CONJURE unset runs
    ``cd ""``, which succeeds in bash, so the module is imported from the
    user's project instead. Each such call sits under a ``[ -n "$VAR" ]``.
    """
    found, unguarded = 0, []
    for doc in _docs():
        lines = doc.read_text(encoding="utf-8").splitlines()
        in_fence = False
        for number, line in enumerate(lines):
            if line.lstrip().startswith("```"):
                in_fence = not in_fence
                continue
            match = CD_CALL.search(line)
            if not (in_fence and match):
                continue
            found += 1
            above = " ".join(lines[max(0, number - GUARD_WINDOW) : number + 1])
            if f'[ -n "${match.group(1)}" ]' not in above:
                unguarded.append(
                    f"{doc.relative_to(REPO_ROOT).as_posix()}:{number + 1}"
                )
    assert found, "no located-plugin calls found; the sweep is vacuous"
    assert not unguarded, unguarded
