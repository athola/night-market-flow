#!/usr/bin/env python3
"""UserPromptSubmit hook: say how to read a paper the prompt names.

With the skill installed and no hook, a new session given an arXiv link
called WebFetch, was refused, and asked the user to paste the paper
(ADR-0043). It says nothing for any other prompt.
"""

from __future__ import annotations

import json
import re
import shlex
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))
from tome.channels.paper import (
    parse_ref,  # noqa: E402 - hook script must extend sys.path before importing tome
)

# A longer list is a bibliography, not a request to read each one.
_MOST_PAPERS = 10
_PASTED = re.compile(r"<pasted_content\b.*?</pasted_content\b[^>]*>", re.DOTALL)
_NAMES = re.compile(
    r"https?://[^\s<>\"'\]]+|\barxiv:\s?[\w./-]+|\bdoi:\s?10\.\S+|\bPMC\d{4,}\b",
    re.IGNORECASE,
)
# A bare number is an arXiv ID only where the prompt is about a paper.
_BARE = re.compile(r"(?<![\w.$/])\d{2}(?:0[1-9]|1[0-2])\.\d{5}(?:v\d+)?(?![\w.]*\d)")
_ABOUT_PAPERS = re.compile(r"\b(?:arxiv|papers?|preprints?)\b", re.IGNORECASE)


def advice(prompt: str) -> str | None:
    """How to read the papers this prompt names, or None when it names none."""
    prompt = _PASTED.sub(" ", prompt)
    names = _NAMES.findall(prompt)
    if _ABOUT_PAPERS.search(_NAMES.sub(" ", prompt)):
        names += _BARE.findall(_NAMES.sub(" ", prompt))
    papers: dict[str, None] = {}
    for name in names:
        try:
            ref = parse_ref(name.replace(" ", "").rstrip(".,;:!?)"))
        except ValueError:
            continue
        if ref.kind in {"arxiv", "pmc", "doi"}:
            papers[ref.id] = None
    if not 0 < len(papers) <= _MOST_PAPERS:
        return None
    source = shlex.quote(str(_ROOT / "src"))
    command = f"PYTHONPATH={source} python3 -m tome.channels.fetch paper " + " ".join(
        shlex.quote(p) for p in papers
    )
    return (
        f"To read the paper named here, run `{command}` with Bash. It saves the "
        "full text, equations and tables, and prints the path. WebFetch returns "
        "only a summary. On status `network` or `waiting`, run it again. Do not "
        "ask the user to download or paste the paper unless it reports "
        "`no_open_copy`."
    )


def main() -> None:
    """Read the hook input and print the advice as context."""
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    prompt = event.get("prompt") if isinstance(event, dict) else None
    text = advice(prompt) if isinstance(prompt, str) else None
    if text:
        output = {"hookEventName": "UserPromptSubmit", "additionalContext": text}
        print(json.dumps({"hookSpecificOutput": output}))


if __name__ == "__main__":
    main()
