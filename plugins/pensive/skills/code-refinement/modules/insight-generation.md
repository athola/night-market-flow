---
name: insight-generation
description: Post codebase-wide insights from refinement analysis
---

## Code Refinement Insight Generation

After completing the code refinement analysis, post
findings as insights to GitHub Discussions for tracking.

### When to Run

Run this module AFTER the refinement analysis is complete.
Post findings of type Optimization, Bug Alert, or
Improvement.

### Process

1. Collect refinement findings from the analysis
2. Map refinement categories to insight types:
   - Duplication: `[Optimization]`
   - Algorithm issues: `[Optimization]`
   - Clean code violations: `[Improvement]`
   - Error handling gaps: `[Bug Alert]`
   - Architecture misfit: `[Improvement]`

3. Post via the insight engine:

`${CLAUDE_PLUGIN_ROOT}` is not substituted in a file loaded by Read, and
the Bash tool does not set it. Set it first to the pensive plugin
directory, which holds `skills/` and `scripts/`.

```bash
python3 "${CLAUDE_PLUGIN_ROOT:?set it to the pensive plugin directory}/scripts/_vendored_leyline_sibling_plugins.py" \
  abstract scripts/post_insights_to_discussions.py <<'JSON'
[
  {
    "type": "<type>",
    "severity": "<high|medium>",
    "skill": "<skill or file>",
    "summary": "<finding>",
    "evidence": "<evidence>",
    "recommendation": "<recommendation>",
    "source": "code-refinement"
  }
]
JSON
```

   It posts only with `ABSTRACT_GITHUB_POSTING=1` set, and otherwise
   prints the findings. If it reports that abstract is not installed,
   skip this step and say so.

4. The posting script handles all dedup automatically

### Quality Filters

Only post findings that meet these criteria:

- Severity is "high" or "medium"
- The finding is specific (not generic advice)
- Evidence references concrete code locations
- Recommendation is specific enough to complete within one PR
