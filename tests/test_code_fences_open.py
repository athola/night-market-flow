r"""A code block opens with bare backticks, so no fence is escaped.

Nine files opened theirs with ``\`\`\```, which renders the commands as a
paragraph with the line breaks gone. An escaped fence inside a real block is
text about fences and stays.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_FENCE = re.compile(r"\s*(`{3,}|~{3,})(.*)")
_ESCAPED = re.compile(r"\s*\\`\\`\\`")


def escaped_fences(text: str) -> list[int]:
    """Return the lines that escape a fence outside every code block."""
    found, fence = [], ""
    for number, line in enumerate(text.splitlines(), 1):
        match = _FENCE.match(line)
        if not fence:
            fence = match.group(1) if match else ""
            if _ESCAPED.match(line):
                found.append(number)
        elif match and match.group(1).startswith(fence) and not match.group(2).strip():
            fence = ""
    return found


def test_an_escape_counts_only_outside_a_block() -> None:
    assert escaped_fences("\\`\\`\\`bash\nls\n") == [1]
    assert escaped_fences("```markdown\n\\`\\`\\`bash\n```\n\\`\\`\\`\n") == [4]


def test_no_tracked_document_escapes_a_fence() -> None:
    listed = subprocess.run(
        ["git", "ls-files", "*.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    broken = {
        name: lines
        for name in listed.stdout.splitlines()
        if (ROOT / name).is_file()
        and (lines := escaped_fences((ROOT / name).read_text(encoding="utf-8")))
    }
    assert broken == {}
