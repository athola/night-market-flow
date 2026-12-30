---
name: insight-generation
description: Post PR-scoped insights to GitHub Discussions
---

## PR Insight Generation

After completing the PR review analysis, generate insights
from the review findings and post them to Discussions.

### When to Run

Run this module AFTER the main review is complete and
findings have been documented. Only generate insights for
findings with severity "high" or "medium".

### Process

1. Collect review findings from the current PR analysis
2. For each high/medium finding, create a Finding object:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/_vendored_leyline_sibling_plugins.py" \
  abstract scripts/post_insights_to_discussions.py <<'JSON'
[
  {
    "type": "PR Finding",
    "severity": "<high|medium>",
    "skill": "",
    "summary": "PR #<number>: <finding>",
    "evidence": "<evidence>",
    "recommendation": "<recommendation>",
    "source": "pr-review",
    "related_files": ["<path>"]
  }
]
JSON
```

   It posts only with `ABSTRACT_GITHUB_POSTING=1` set, and otherwise
   prints the findings. If it reports that abstract is not installed,
   skip this step and say so.

3. The posting script handles all dedup automatically
4. Report posted URLs in the review summary

### Finding Types

Map review categories to insight types:

| Review Category | Insight Type |
|----------------|-------------|
| Security issue | `[Bug Alert]` |
| Logic error | `[Bug Alert]` |
| Performance concern | `[Optimization]` |
| Code quality | `[Improvement]` |
| Test gap | `[PR Finding]` |
| Architecture issue | `[PR Finding]` |
