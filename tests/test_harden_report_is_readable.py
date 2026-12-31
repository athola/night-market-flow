"""The report /harden writes is one that the posting script can read.

The playbook passed its report to a parser written for /pr-review. The two
layouts shared no heading, so the script found nothing and posted nothing.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins/abstract/scripts"))

from post_review_insights import parse_review_markdown  # noqa: E402 - needs the path

PLAYBOOK = ROOT / "plugins/pensive/skills/harden-playbook/SKILL.md"


def test_the_documented_report_yields_its_findings() -> None:
    template = re.search(
        r"```markdown\n(# Hardening Report.*?)\n```", PLAYBOOK.read_text("utf-8"), re.S
    )
    assert template, "the playbook shows no report template"
    summary = parse_review_markdown(template.group(1))

    assert [b["title"] for b in summary.blockers] == ["Unsafe deserialization"]
    assert "CWE-502" in summary.blockers[0]["body"]
    assert [n["id"] for n in summary.non_blocking] == ["NB1"]
    assert summary.non_blocking[0]["where"] == "`src/z.py:8`"
