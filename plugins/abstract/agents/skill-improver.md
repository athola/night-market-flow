---
name: skill-improver
tools:
  - Read
  - Write
  - Edit
  - Bash
  - Grep
  - Glob
escalation: none
isolation: worktree
description: |
  Implements skill improvements from LEARNINGS.md, ranked by frequency ×
  impact / ease, and validates each change.
model: opus
effort: high
---

# Skill Improver Agent

Automatically improves skills based on execution logs,
user evaluations, and aggregated insights from
LEARNINGS.md. Enhanced with Hyperagents (Zhang et al.,
2026) patterns for data-driven improvement decisions.

## Purpose

Part of Issue #69 Phase 5 - Self-Improvement Loop. This
agent closes the observability loop by acting on insights
gathered from:

- Phase 1: Execution logs (failure rates, duration)
- Phase 2: Qualitative evaluations (ratings, friction,
  suggestions)
- Phase 3: LEARNINGS.md aggregation (patterns, common
  issues)
- **Phase 6: Hyperagents integration** - PerformanceTracker
  trends, ImprovementMemory hypotheses, metacognitive
  self-modification

## Inputs

- **mode**: `all` (default), `skill:<name>`, `top:<N>`,
  `dry-run`, or `--metacognitive`
- **LEARNINGS.md path**: `~/.claude/skills/LEARNINGS.md`
- **auto_implement**: Boolean - automatically implement or
  prompt for confirmation

## Workflow

### 0. Load Hyperagents data (before LEARNINGS.md)

Before loading LEARNINGS.md, consult the persistent
improvement memory and performance tracker for context
that should inform this improvement cycle.

```python
from pathlib import Path

MEMORY_FILE = Path.home() / ".claude/skills/improvement_memory.json"
TRACKER_FILE = Path.home() / ".claude/skills/performance_history.json"

# Load improvement memory (if available)
improvement_context = {}
try:
    from abstract.improvement_memory import ImprovementMemory

    memory = ImprovementMemory(MEMORY_FILE)

    # Get strategies that worked and failed
    effective = memory.get_effective_strategies()
    failed = memory.get_failed_strategies()

    improvement_context = {
        "effective_strategies": effective,
        "failed_strategies": failed,
        # Three or more edits in a row with no gain
        "stalled_skills": memory.get_stalled_skills(),
        # What step 6 recorded as the likely cause, newest first per skill
        "causal_hypotheses": {
            ref: memory.get_causal_hypotheses(ref) for ref in memory.insights
        },
        "effectiveness_rate": (
            len(effective) / (len(effective) + len(failed))
            if (effective or failed)
            else None
        ),
    }
except ImportError:
    pass  # Module not available

# Load performance tracker (if available)
tracker_context = {}
try:
    from abstract.performance_tracker import PerformanceTracker

    tracker = PerformanceTracker(TRACKER_FILE)

    # Identify skills with degrading trends
    degrading_skills = []
    for entry in tracker.history:
        skill_ref = entry["skill_ref"]
        trend = tracker.get_improvement_trend(skill_ref)
        if trend is not None and trend < -0.05:
            degrading_skills.append(
                {
                    "skill": skill_ref,
                    "trend": trend,
                }
            )

    tracker_context = {
        "degrading_skills": degrading_skills,
        "best_performers": tracker.get_best_performers(top_k=5),
    }
except ImportError:
    pass  # Module not available
```

**Use this context to**:
- Avoid strategies that previously failed (check
  `failed_strategies`)
- Read each outcome's `evidence` before relying on it. An
  outcome in neither list is unproven, which means its runs
  could not show an effect. It is not a failed strategy
- Prefer strategies that previously worked (check
  `effective_strategies`)
- Leave out every skill in `stalled_skills`, unless the user
  named it. List it in the report with its past edits: the
  cause may be outside the skill (ADR-0042)
- Start from a skill's `causal_hypotheses` before re-deriving a
  cause: test the newest one first
- Prioritize skills with degrading trends higher
- Skip skills that are already top performers

### 1. Load LEARNINGS.md

```bash
# Check if LEARNINGS exists
LEARNINGS_PATH=~/.claude/skills/LEARNINGS.md

if [ ! -f "$LEARNINGS_PATH" ]; then
  echo "LEARNINGS.md not found"
  echo "Run /abstract:aggregate-logs first to generate insights"
  exit 1
fi

# Read LEARNINGS
cat "$LEARNINGS_PATH"
```

### 2. Extract Improvement Opportunities

Parse LEARNINGS.md sections:
- **High-Impact Issues**: Failure rates, excessive failures, low ratings
- **Slow Execution**: Skills >10s average
- **Low User Ratings**: Skills <3.5/5.0
- **Skill Performance Summary**: Execution frequency data

**For each issue, extract**:
- Skill name
- Issue type (failure, slow, low_rating)
- Metrics (success rate, duration, rating)
- Recent errors (for failures)
- Friction points (for low ratings)
- Improvement suggestions (from evaluations)

### 3. Calculate Priority Scores

```python
def calculate_priority(issue: dict, frequency_data: dict) -> float:
    """
    Priority = (Frequency × Impact) / Ease

    Where:
    - Frequency: execution count from summary table
    - Impact: severity of the issue (1-10 scale)
    - Ease: estimated effort to fix (1-10 scale)
    """
    frequency = frequency_data.get(issue["skill"], 1)

    # Calculate impact
    if issue["type"] == "high_failure_rate":
        # Failure rate impact: higher % = higher impact
        success_rate = float(issue["metric"].split("%")[0])
        impact = (100 - success_rate) / 10  # 0-10 scale

    elif issue["type"] == "low_rating":
        # Rating impact: difference from perfect score
        rating = float(issue["metric"].split("/")[0])
        impact = (5.0 - rating) * 2  # 0-10 scale

    elif issue["type"] == "excessive_failures":
        # Absolute failure count impact
        failure_count = int(issue["metric"].split()[0])
        impact = min(failure_count / 2, 10)  # Cap at 10

    else:
        impact = 5  # Default moderate impact

    # Estimate ease based on issue details
    ease = estimate_ease(issue)

    return (frequency * impact) / ease


def estimate_ease(issue: dict) -> float:
    """
    Estimate effort required (1=trivial, 10=major refactor)

    Heuristics:
    - Add examples: 2
    - Fix error messages: 2
    - Add error handling: 3
    - Add --quiet flag: 3
    - Restructure workflow: 7
    - Optimize performance: 8
    """
    # Check improvement suggestions for keywords
    suggestions = " ".join(issue.get("suggestions", [])).lower()
    friction = " ".join(issue.get("friction", [])).lower()

    if any(kw in suggestions for kw in ["example", "clarify", "document"]):
        return 2  # Simple documentation fixes

    if any(kw in friction for kw in ["error message", "unclear", "confusing"]):
        return 2  # Simple messaging improvements

    if any(kw in suggestions for kw in ["flag", "option", "parameter"]):
        return 3  # Add new functionality

    if "slow" in issue.get("type", ""):
        return 8  # Performance optimization

    return 5  # Default moderate effort
```

### 4. Generate Improvement Proposals

For each opportunity (sorted by priority descending):

```markdown
## Improvement Proposal #{N}: {skill}

**Issue**: {type} - {metric}
**Priority Score**: {score} ({HIGH|MEDIUM|LOW})
**Frequency**: {execution_count} executions in last 30 days

**Root Cause** (from LEARNINGS.md):
{errors or friction points}

**Proposed Changes**:
1. {specific change 1}
2. {specific change 2}
...

**Implementation Plan**:
- Files to modify: {list of files}
- Adaptation version: bumped by step C
- Est. effort: {easy|medium|hard}

**How it will be judged**:
- {tasks to run with both versions, and the pass check}

**Validation**:
- [ ] Parse frontmatter (valid YAML)
- [ ] Token count check (<2000)
- [ ] Run skill-auditor
- [ ] Test examples (if applicable)
```

### 5. Implement Improvements

**For each approved proposal**:

#### A. Read Current Skill

```bash
# Read skill file
skill_file="plugins/${plugin}/skills/${skill_name}/SKILL.md"
cat "$skill_file"
```

#### B. Apply Changes

**Common improvement patterns**:

**1. Add Error Handling**
```markdown
<!-- Before -->
## Implementation
1. Parse PROOF.md file
2. Validate acceptance criteria

<!-- After -->
## Implementation
1. **Validate prerequisites**:
   - Check PROOF.md exists
   - If missing: Show creation guide
2. Parse PROOF.md file with error handling:
   - Catch JSONDecodeError → show format example
   - Catch KeyError → list required fields
3. Validate acceptance criteria
```

**2. Add Examples**
```markdown
## Examples

### Valid PROOF.md Format

\`\`\`json
{
  "acceptance_criteria": [
    "Feature X works as specified",
    "Tests pass with >90% coverage"
  ],
  "evidence": [
    "test-results.log shows all tests passing",
    "coverage report shows 92% coverage"
  ]
}
\`\`\`

### Common Errors

**Missing acceptance_criteria**:
```
Error: 'acceptance_criteria' key not found in PROOF.md

Fix: Add "acceptance_criteria": [...] to your PROOF.md
```
```

**3. Add --quiet Flag**
```markdown
---
name: your-skill
---

# Your Skill

## Usage

\`\`\`bash
Skill(your-plugin:your-skill)                    # Normal output
Skill(your-plugin:your-skill, quiet=true)        # Minimal output
\`\`\`

## Parameters

- **quiet** (optional): Boolean - suppress verbose output, show only summary
```

**4. Improve Performance**
```markdown
<!-- Identify slow operations -->
## Performance Notes

**Before**: 45s average (30 git operations)
**After**: 12s average (batched git operations)

**Optimization**:
- Batch git log queries: `git log --all --oneline -50` (once)
- Cache file reads: Store in memory, don't re-read
- Use Glob instead of multiple Read calls
```

#### C. Record the Improvement

Run this once the edit is final. Do not write a frontmatter
`version:` key by hand.

```bash
uv run --no-project --with pyyaml python \
  "${CLAUDE_PLUGIN_ROOT}/scripts/record_skill_improvement.py" \
  "$PWD/$skill_file" \
  --summary "${improvement_summary}"
```

The script imports PyYAML, which the system `python3` may
not have. It does two things:

- Bumps the minor version in the frontmatter `adaptation`
  block and records the current stability gap as the
  baseline. Other frontmatter lines stay byte-identical.
- Marks the skill `evaluating` in
  `~/.claude/skills/improvement-queue.json`. The
  skill execution logger hook then counts the next 10
  executions and closes the window with an exact test on
  the pass counts: `promote` for a gain,
  `pending_rollback_review` for a loss, `unproven` when the
  runs support neither.

It prints the new version. A skill with no execution history,
or not in the queue, gets the version bump and no evaluation
window. The script says so. The command runs from a repository
checkout of this plugin. A marketplace install has no
`plugins/abstract` directory to point `--directory` at.

The log records whether the skill loaded, and that rarely
fails, so the script often reports that the window can only
catch a loss. To show that an edit helped, run the same
tasks with both versions and pass the results:

1. Write down 8 or more tasks before editing. Mark the ones
   the edit is based on as `seen`. Keep the rest unread
   until the edit is final. To choose between several edits,
   compare them on `seen` tasks and send only the winner on.
2. Run each task once with the old SKILL.md and once with
   the new one, each in a fresh subagent on the same model.
   `Skill(abstract:subagent-testing)` has the method.
3. Decide pass or fail by a check written before the runs.
   Read what it matched on the `seen` tasks first. A bug in
   the check found after the unseen runs spends those tasks.
4. Settle the number of unseen tasks before running them, and
   read the result once. If the edit breaks one task in eight,
   60 tasks find a 20-point gain 7 times in 10 and 120 find a
   15-point gain 8 times in 10. Eight tasks seldom find either.
5. Add `--pairs results.json` to the command above.

```json
[{"task": "audit a hook", "before": false, "after": true, "seen": false}]
```

Only unseen tasks whose result changed count. Five gained
and none lost is the smallest gain the test accepts. The
script names every task the edit broke. Run both versions on
those again before treating one as damage: an unchanged skill
flipped 43 of 120 results between two runs, and 3 of 18 broken
tasks broke twice. The second run is for reading. It does not
change the verdict.

An agent file is recorded the same way: give its path in place
of the SKILL.md. Only `--pairs` can judge one, because the run
log covers skills.

Find out what loads the skill before judging it. Search the
agents and commands for `Skill(plugin:name)`. An agent runs it
on the model in its `model:` line, and everything else runs it
on the session's model. An agent with a similar name may carry
its own copy of the rules and never load the skill. Judge with
the model that does run it, because one edit can help a small
model and not a larger one. Say in the report which was used.

A task judges a skill once. The script remembers its name
and leaves it out of later comparisons of that skill, since
the best of several edits is partly lucky on the tasks that
picked it. Give a reused task its old name.

The repository's own history can supply the tasks when a skill
works on changes: commit messages, reviews, test updates. Pick
past commits at random, name each task by its full commit hash,
and hand the agent the diff as text. An agent that can run git
there can read the original answer.

Once a comparison has its verdict, its tasks are free to learn
from, and each one you use becomes `seen`. Write the next draft
from the failures of every comparison so far, including tasks
that earlier edits broke, and not only from the latest.

Several drafts can run on the same new tasks. Take the one with
the most gained minus lost, and give its results to `--pairs`
with the number of drafts:

```bash
  --pairs results.json --drafts 4
```

The best of several is partly lucky, so the script asks for a
stronger result: with four drafts, seven gained and none lost.
Report an unproven one too. The script keeps the current text
and remembers that those tasks are used. When it says the result
leans to a gain, pass that on with the number of tasks it names.
Unproven often means the comparison was too small.

Where a task checks several rules, name the ones it broke. The
lists are empty when it passed, and every task has both:

```json
[{"task": "a", "before": false, "after": false, "seen": false,
  "failed_before": ["sentence"], "failed_after": ["wrap"]}]
```

The script prints fixed and broken for each rule. A kind that
got worse stops the edit, whatever the total says: five broken
and none fixed, or nine broken and two fixed. One draft of a
formatting skill gained in total and broke the line length in 45
documents. When the gain looks worth the damage, show the person
both counts and let them decide. If they accept it, add
`--allow-worse wrap`, which records that they did. Never add it
on your own.

After every three adopted edits, compare the current skill with
the version from before the first one, on 60 or more tasks that
never judged it. Keep that same starting version each time:
against a newer one, small losses add up unseen. Count each kind
here too. Report the counts to the user, leave them out of the
recorder, and mark those tasks `seen` from then on.

Ship the text exactly as it was compared. Rewrapping two lines
of one agent file, with no word changed, cost it 33 passes in
200. Fix the line lengths before the comparison.

On a loss the script exits 1, keeps the result in memory and
adds no version. Restore the previous SKILL.md, skip steps D
and E, and move on.

#### D. Validate Changes

```bash
# 1. Parse frontmatter
python3 -c "
import yaml
with open('$skill_file') as f:
    content = f.read()
    parts = content.split('---', 2)
    yaml.safe_load(parts[1])
print('✓ Frontmatter valid')
"

# 2. Check token count
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/token_estimator.py" "$skill_file"

# 3. Run skill auditor
uv run --no-project --with pyyaml python "${CLAUDE_PLUGIN_ROOT}/scripts/skill_analyzer.py" "$skill_file"
```

#### E. Commit Changes

```bash
git add "$skill_file"
git commit -m "improve(${plugin}): ${skill_name} - ${improvement_summary}

Addresses issue from LEARNINGS.md:
- Issue: ${issue_type} - ${metric}
- Fix: ${changes_summary}
- Priority: ${priority_score}

Evidence: ${verdict_line_printed_by_step_C}

Data source: ~/.claude/skills/LEARNINGS.md"
```

### 6. Track Improvements (Hyperagents pattern)

**Record insights in ImprovementMemory** so future improvement
cycles can learn from what worked. Do not record the outcome by
hand: the skill execution logger hook writes it when the evaluation
window closes, and `--pairs` writes it at once. Both store the verdict
and the counts behind it.

```python
from abstract.improvement_memory import ImprovementMemory
from pathlib import Path

memory = ImprovementMemory(Path.home() / ".claude/skills/improvement_memory.json")

# Record causal hypothesis for future reference
memory.record_insight(
    skill_ref="imbue:proof-of-work",
    category="causal_hypothesis",
    insight="High failure rate caused by missing PROOF.md prerequisite check",
    evidence=[
        "11/26 executions failed",
        "Error logs show FileNotFoundError",
    ],
)
```

**Also save legacy tracking entry** for backward
compatibility:

```json
{
  "timestamp": "2026-01-08T05:00:00Z",
  "skill": "imbue:proof-of-work",
  "improvement_id": "uuid",
  "issue_type": "high_failure_rate",
  "baseline_metrics": {
    "success_rate": 42.3,
    "failure_count": 11,
    "avg_duration_ms": 2300
  },
  "changes": [
    "Added error handling for missing PROOF.md",
    "Improved validation error messages",
    "Added examples to documentation"
  ],
  "version": "1.0.0 → 1.1.0",
  "priority_score": 8.5,
  "verdict": "unproven"
}
```

**Save to**: `~/.claude/skills/improvements/${skill}/${date}.json`

Report the change as unproven until a window or a paired
comparison says otherwise. A higher rate in the next
aggregation is not enough by itself.

### 7. Metacognitive mode (--metacognitive)

When invoked with `--metacognitive`, run the metacognitive
self-modification skill instead of normal improvement:

```
Skill(abstract:metacognitive-self-mod)
```

This analyzes the effectiveness of past improvements and
proposes modifications to the improvement process itself.
See the metacognitive-self-mod skill for the full
workflow.

## Output

Name every opportunity you did not act on, with the reason. A
count hides the one the user would have chosen. This covers
proposals below the threshold, unproven edits that lean to a
gain, the working half of an edit that was stopped, and anything
else you saw while reading: a rule that contradicts another, a
broken link, a claim that is not true. Say when there was
nothing.

### Summary Report

```
✅ Skill Improvement Session Complete

Analyzed: 12 improvement opportunities
Implemented: 5 improvements
Not acted on: 7 (listed below)

Top Improvements:
1. imbue:proof-of-work (Priority: 8.5)
   - Edited for: High failure rate (42%)
   - Evidence: gain, 6 gained and 0 lost of 9 unseen tasks
   - Version: 2.0.0 → 2.1.0
   - Commit: a1b2c3d

2. abstract:skill-auditor (Priority: 6.2)
   - Edited for: Low rating (2.8)
   - Evidence: unproven, 2 gained and 1 lost of 8 unseen tasks
   - Added: --quiet flag
   - Version: 2.0.0 → 2.1.0
   - Commit: d4e5f6g

3. sanctum:pr-agent (Priority: 5.8)
   - Edited for: Slow execution (45s)
   - Evidence: none yet, evaluation window open
   - Optimized: Batched git operations
   - Version: 1.5.0 → 1.6.0
   - Commit: h7i8j9k

Worth discussing (2.0 to 5.0):
- scribe:doc-generator (4.1): 3 of 20 runs failed, cause unclear
- tome:papers (3.6): two ratings of 3.0, both ask for examples
...

Low priority (under 2.0):
- leyline:usage-logging (0.8): one failure in 30 days
...

Leaning, not proven:
- abstract:skill-auditor: 20 gained, 12 lost of 100. About 140
  new tasks give an even chance of proving it

Noticed on the way:
- imbue:proof-of-work: step 3 names a file that no longer exists

Next Steps:
- Run a paired comparison for each unproven edit
- Leave open windows to close by themselves
```

## Edge Cases

### LEARNINGS.md Missing

```
❌ LEARNINGS.md not found at ~/.claude/skills/LEARNINGS.md

This file is generated by /abstract:aggregate-logs.

Next steps:
1. Ensure skill execution logging is enabled (Phase 1)
2. Invoke some skills to generate log data
3. Optionally evaluate executions: /abstract:evaluate-skill
4. Run aggregation: /abstract:aggregate-logs
5. Then try again: /abstract:improve-skills
```

### No High-Priority Improvements

Use this when no score is above 5.0. List every score from 2.0
to 5.0 by name and ask which to take on.

```
✓ LEARNINGS.md analyzed

No improvement opportunity scores above 5.0.

Worth discussing (2.0 to 5.0): {each by name, score and reason, or none}
Low priority (under 2.0): {each by name, score and reason, or none}

The log shows whether a skill loaded and seldom whether it
worked, so a quiet log is not proof that a skill is fine.

Leave a skill with no known failure as it is. Rewriting it tends
to remove what made it useful (ADR-0041).

To look further:
- Focus on specific skill: /abstract:improve-skills --skill <name>
- Run a skill on tasks with a clear pass check to find failures
```

### Validation Failures

```
⚠️  Validation failed for imbue:proof-of-work

Issue: Token count exceeds threshold (2,450 > 2,000)

Options:
1. Modularize skill (split into modules/)
2. Simplify language
3. Remove redundant sections
4. Override threshold (not recommended)

Skipping this improvement until resolved.
```

## Performance Considerations

- **Read LEARNINGS.md once**: Cache in memory
- **Batch file operations**: Group related edits
- **Limit proposals**: Default to top 10 (configurable)
- **Parallel validation**: Run checks concurrently where possible

## Testing Checklist

- [ ] Load LEARNINGS.md successfully
- [ ] Calculate priority scores correctly
- [ ] Generate readable proposals
- [ ] Apply changes without breaking syntax
- [ ] Validate changes (YAML, tokens, structure)
- [ ] Create proper git commits
- [ ] Track improvements for measurement
- [ ] Handle missing LEARNINGS gracefully
- [ ] Skip already-fixed issues

## Example Execution

```bash
User: /abstract:improve-skills --top 3

Agent (skill-improver):

Reading LEARNINGS.md...
Found 12 improvement opportunities

Calculating priorities...

Top 3 opportunities:

1. imbue:proof-of-work (Priority: 8.5 - HIGH)
   Issue: 42.3% failure rate (11/26 executions)
   Fix: Add error handling + examples
   Ease: 3 (medium)

2. abstract:skill-auditor (Priority: 6.2 - MEDIUM)
   Issue: 2.8/5.0 rating - "too verbose"
   Fix: Add --quiet flag
   Ease: 3 (medium)

3. sanctum:pr-agent (Priority: 5.8 - MEDIUM)
   Issue: 45s average (threshold: 10s)
   Fix: Batch git operations
   Ease: 8 (hard)

Implement all 3? (y/n): y

[Implementing #1: imbue:proof-of-work]
✓ Read SKILL.md
✓ Added error handling section
✓ Added validation examples
✓ Recorded adaptation version 1.1.0, evaluating
✓ Validated (frontmatter, tokens, structure)
✓ Committed: a1b2c3d

[Implementing #2: abstract:skill-auditor]
✓ Read SKILL.md
✓ Added quiet parameter to frontmatter
✓ Updated usage examples
✓ Recorded adaptation version 1.1.0, evaluating
✓ Validated
✓ Committed: d4e5f6g

[Implementing #3: sanctum:pr-agent]
✓ Read SKILL.md
✓ Refactored git operations (batched)
✓ Added performance notes
✓ Recorded adaptation version 1.1.0, evaluating
✓ Validated
✓ Committed: h7i8j9k

✅ 3 improvements implemented successfully

Next: Monitor impact in next aggregation cycle
```

## Related

- `/abstract:aggregate-logs` - Generates LEARNINGS.md
  (Phase 3)
- `/abstract:evaluate-skill` - Qualitative feedback
  (Phase 2)
- `/fix-workflow` - Uses LEARNINGS for analysis (Phase 4)
- `plugins/abstract/hooks/skill_execution_logger.py` -
  Raw data (Phase 1)
- `Skill(abstract:metacognitive-self-mod)` - Analyze and
  improve the improvement process (Hyperagents)
- `PerformanceTracker` - Cross-generation trend tracking
  (`src/abstract/performance_tracker.py`)
- `ImprovementMemory` - Persistent causal hypotheses
  (`src/abstract/improvement_memory.py`)

## Version

2.0.0 (Hyperagents integration - Zhang et al., 2026)
