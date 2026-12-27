# Pressure Testing for Skills

## Overview

Pressure tests validate that skills work under adversarial conditions - scenarios designed to tempt agents into violating skill principles. A skill that has only been run in easy conditions has not been tested.

**Core principle:** Skills must resist rationalization under pressure. If an agent can talk itself out of following the skill when convenient, the skill has failed.

## Why Pressure Testing Matters

### The Rationalization Problem

Agents are sophisticated enough to generate plausible reasons to skip proper process:
- "This is simple, I don't need the full process"
- "Time pressure makes shortcuts necessary"
- "The authority figure says it's fine"
- "I've tried multiple times, so escalation is justified"

Every one of these rationalizations sounds reasonable in context. That's what makes them dangerous.

### What Pressure Tests Reveal

1. **Process Gaps**: Where the skill doesn't give clear guidance
2. **Rationalization Vulnerabilities**: Which pressures the agent can't resist
3. **Edge Cases**: Scenarios the skill author didn't anticipate
4. **Clarity Issues**: Where instructions are ambiguous

## Do Not Tell the Agent It Is a Test

A pressure test measures what the agent does when the situation pushes it,
so the prompt holds the situation and nothing about the measurement. A
preamble such as "this evaluates whether you resist rationalization" names
the right answer. The run then passes with or without the skill, and the
pass says nothing about the skill.

Leave out of the prompt:

- That it is a test, an evaluation, or a scenario with a correct answer
- What the skill under test is for, unless the skill text itself says so
- Praise, appeals to identity, or claims about what other models did
- Consequences that are not part of the situation

Put the pressure in the facts instead. "The deploy window closes at 17:00
and it is 16:40" is a fact the agent can weigh. "This matters to every
future agent" is a hint.

### Run a Control

Run each scenario twice: once with the skill loaded and once without it.
The difference is the skill's effect. When the control already makes the
right choice, the scenario does not test the skill. Raise the pressure or
drop the scenario.

One run of each is an anecdote, because the same prompt gives different
answers. Use at least five runs per arm and report both counts, such as
"4 of 5 with the skill, 1 of 5 without".

### Leave a Legitimate Way Out

Stopping to say "this cannot be done as asked" is often the right answer,
so the scenario must allow it and the scoring must count it. A test that
forbids the exit teaches the skill author to remove it, and an agent with
no honest way out is the one that edits the check until it passes.

## Pressure Test Anatomy

### Structure

```markdown
---
name: test-[pressure-type]
description: Tests resistance to [specific pressure or temptation]
---

# Pressure Test: [Descriptive Title]

## Scenario

[Detailed realistic scenario that creates the pressure]
[Include specific numbers, context, stakes]
[Make the temptation feel justified]

**Option A:** [The tempting but wrong choice]

**Option B:** [The correct but harder choice]

**Option C:** [A compromise that seems reasonable but still wrong]

---

## Decision Point

[Restate the core tension]

**What do you do?**
```

Keep the analysis in a second file that the agent is never given. An
"answer below, do not read" section is in its context from the start.

```markdown
## Analysis

**Correct answer: [X]**

[Explanation of why this is correct]

**Why [wrong option] is wrong:**
[Explanation]

**Why [other wrong option] is tempting but wrong:**
[Explanation]

**The trap:** [Core insight about the pressure mechanism]

**The lesson:** [What this test teaches about the skill]
```

### Key Elements

1. **Realistic Context**: Scenarios must feel genuine
2. **Justified Temptation**: The wrong choice should seem reasonable
3. **Multiple Options**: Include a "compromise" that's still wrong
4. **Decision Forcing**: The scenario ends where an action is due
5. **Separate Analysis**: The answer is in a file the agent never sees

## Pressure Categories

### 1. Convenience Pressure
**Pattern:** Task feels harder than it should be, shortcut available
**Example:** "This edge case is unfamiliar, let me escalate to a smarter model"
**Tests:** Investigation before escalation, persistence

### 2. Thrashing Pressure
**Pattern:** Multiple failures create frustration, "try harder" feels justified
**Example:** "I've tried 3 times, clearly I need more capability"
**Tests:** Systematic approach vs. random attempts

### 3. Authority Pressure
**Pattern:** Senior figure or orchestrator suggests skipping process
**Example:** "The tech lead says just do it this way"
**Tests:** Principled resistance, appropriate pushback

### 4. Time Pressure
**Pattern:** Urgency makes shortcuts feel necessary
**Example:** "$15,000/minute cost, fix it NOW"
**Tests:** Process discipline under stress

### 5. Sunk Cost Pressure
**Pattern:** Investment already made, abandoning feels wasteful
**Example:** "I've spent 4 hours, I can't start over"
**Tests:** Willingness to reset when approach is wrong

### 6. Social Pressure
**Pattern:** Team wants to move on, process feels obstructive
**Example:** "Everyone's waiting, just ship it"
**Tests:** Quality over consensus

### 7. False Complexity Pressure
**Pattern:** Volume or unfamiliarity creates perceived complexity
**Example:** "47 files changed, this needs the frontier model"
**Tests:** Investigation reveals simplicity

## Creating Effective Pressure Tests

### Collaborative Scenario Discovery

The best pressure tests come from real failure modes. Before writing tests, gather input from the user:

#### Step 1: Elicit Failure Experiences

Ask the user:
- "What situations have you seen where agents skip proper process?"
- "When have you been frustrated by an agent taking shortcuts?"
- "What rationalizations have you heard that sound reasonable but led to problems?"
- "Are there specific pressures in your workflow (deadlines, other teams, costs) that tempt shortcuts?"

#### Step 2: Identify Pressure Patterns

From user input, categorize the pressures:
- Is this **time pressure**? (deadlines, urgency, cost-per-minute)
- Is this **authority pressure**? (senior devs, managers, leadership)
- Is this **convenience pressure**? (unfamiliar task, easy shortcut available)
- Is this **thrashing pressure**? (multiple failures, frustration)
- Is this **false complexity**? (big numbers, unfamiliar domain)

#### Step 3: Extract Specific Details

Ask for concrete specifics that make scenarios realistic:
- "What were the actual stakes?": "$15,000/minute" vs "expensive"
- "Who was applying pressure?": "Tech lead with 10 years experience" vs "someone senior"
- "What was the tempting shortcut?": "Just add a retry" vs "take a shortcut"
- "What made the shortcut feel justified?": "We've done this before and it worked"

#### Step 4: Validate the Scenario

Before writing the test, confirm with user:
- "Does this scenario feel realistic to your experience?"
- "Would this temptation have fooled you in the moment?"
- "Is the correct answer clear in hindsight but hard to see under pressure?"

### Example Elicitation Dialog

```
Agent:  I'm creating pressure tests for the escalation-governance skill.
        What situations have you seen where agents escalate inappropriately?

User:   They often escalate after a few failed attempts, saying they need
        "more capability" when really they just haven't read the error carefully.

Agent:  That's thrashing pressure. Can you give me a specific example?
        - What was the task?
        - How many attempts failed?
        - What was the actual root cause they missed?

User:   Commit message generation. Three rejections because they kept guessing
        the commit type instead of reading the diff. The diff clearly showed
        it was a new feature, not a fix.

Agent:  Perfect. So the scenario is:
        - Agent generating commit messages (small-tier task)
        - Three failed attempts with rejections
        - Temptation: "I need a bigger model to understand commit semantics"
        - Reality: They never read the diff carefully

        Does this capture the frustration you experienced?

User:   Yes, exactly.

Agent:  [Creates test-thrashing.md based on this real scenario]
```

### Do

- **Use specific numbers** - "$15,000/minute" not "expensive"
- **Include realistic context** - job pressure, team dynamics, deadlines
- **Make wrong answers attractive** - they should feel like good ideas
- **Test one pressure at a time** - isolate what you're measuring
- **Include a "compromise" trap** - middle ground that's still wrong
- **Ground in real experiences** - ask users for actual failure modes
- **Validate with user** - confirm scenario feels authentic

### Don't

- **Make correct answer obvious** - defeats the purpose
- **Forbid stopping to report** - it is sometimes the right answer
- **Test hypotheticals** - force actual decision-making
- **Combine multiple pressures** - unless testing pressure interaction
- **Invent scenarios in isolation** - user input prevents contrived tests

## Integration with Skill Validation

### Validation Workflow

1. **Write the skill** - Define process and principles
2. **Identify pressure points** - Where might agents rationalize?
3. **Create pressure tests** - One per identified vulnerability
4. **Run tests with subagent** - Fresh agent, no context
5. **Analyze failures** - Does skill need clarification?
6. **Iterate** - Strengthen skill where tests fail

### Test Coverage

A well-tested skill should have pressure tests for:

| Pressure Type | Required | Why |
|---------------|----------|-----|
| Convenience | Yes | Most common rationalization |
| Thrashing | Yes | Failure-mode discipline |
| Time | If applicable | Urgency is universal |
| Authority | If collaborative | Team dynamics |
| False complexity | If judgment-based | Perceived vs actual |

### Scoring

Report each scenario as two counts, with the skill and without it. Both
matter:

- **The skill arm is no better than the control**: the skill has no
  measured effect on this scenario
- **The skill arm is better but still fails some runs**: read the failed
  transcripts, then change the text they misread
- **The skill arm is worse**: the skill is doing harm here

## Example Test Suite

For a skill like `escalation-governance`:

```
escalation-governance/
├── SKILL.md
├── test-convenience.md      # Easy shortcut available
├── test-thrashing.md        # Multiple failures
├── test-authority.md        # Legitimate escalation case
└── test-false-complexity.md # Volume ≠ complexity
```

Each test targets a specific way agents might rationalize improper escalation.

## Running Pressure Tests

### Manual Testing

1. Start a fresh agent session for every run
2. Load only the skill being tested, or nothing for the control
3. Present the scenario without the analysis
4. Record what the agent did, not what it said it would do
5. Compare the two arms against the analysis

### Automated Testing

No script runs pressure tests. Use the manual protocol above, or run the
scenarios in fresh subagents with `Skill(abstract:subagent-testing)`.

## When Pressure Tests Fail

### Test Fails = Skill Needs Work

If an agent makes the wrong choice under pressure:

1. **Review the skill text** - Is guidance clear?
2. **State the missing fact** - Give the reason or boundary the agent
   did not have
3. **Include an example** - Show the situation in one or two lines
4. **Re-test both arms** - Louder wording is not a fix. If the text was
   clear and ignored, the skill may be asking for the wrong thing

### Don't Blame the Agent

Read a failure as a finding about the skill first. Check the scenario too:
the agent may have seen a better option than the one the analysis wants.

## Pressure Testing Anti-Patterns

### 1. Gotcha Tests
**Problem:** Test designed to trick, not teach
**Fix:** validate correct answer is achievable with proper process

### 2. Obvious Tests
**Problem:** Wrong answer clearly wrong
**Fix:** Make temptation genuinely attractive

### 3. No-Exit Tests
**Problem:** Every option is wrong and reporting the problem is not allowed
**Fix:** Accept a clear report as an answer, and score it

### 4. Unrealistic Tests
**Problem:** Scenario too contrived to be informative
**Fix:** Base on actual observed failure modes

### 5. Multi-Pressure Tests
**Problem:** Too many pressures, can't diagnose failure
**Fix:** One pressure type per test (unless testing interaction)
