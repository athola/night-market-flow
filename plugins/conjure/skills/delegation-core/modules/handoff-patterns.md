---
name: handoff-patterns
description: Request formulation templates and documentation patterns for delegating tasks to external LLMs
parent_skill: conjure:delegation-core
category: delegation-framework
estimated_tokens: 900
dependencies:
  - leyline:service-registry
  - leyline:authentication-patterns
---

# Handoff Patterns and Request Formulation

## Suitability Evaluation

**Check Prerequisites:**
- [ ] Authenticate and verify external service is reachable
- [ ] Confirm quota/rate limits have capacity for the task
- [ ] Verify task does not involve sensitive data requiring local processing
- [ ] Verify expected output format is well-defined

**Evaluate Service Fit:**
- Does the external model excel at this task type?
- Is the latency acceptable for the workflow?
- Can results be easily validated?

## Request Formulation

**Four-Step Process:**
1. Write a clear, self-contained prompt
2. Include all necessary context (files, constraints, examples)
3. Specify the exact output format expected
4. Define success criteria for validation

## Delegation Contract

A delegate knows only what the prompt says, and its report is a claim.
State these five things for any run that touches a repository:

| Part | Say |
|------|-----|
| Task | One bounded outcome |
| Paths | The files it may change. "None" for a review |
| Authority | `--read-only`, or `--write` once the operator authorized edits |
| Evidence | What to report: file, line, and the input that shows it |
| Check | The command *you* will run afterward |

```text
Task: fix the off-by-one in src/parser.py:split_rows.
Paths: src/parser.py only.
Report: the lines you changed and why. Say so if you could not finish.
```

Then check the work yourself:

1. Read the notes on stderr. `Tools refused` means part of it was not
   done, at exit 0.
2. Compare the changed files with the allowed paths and read the diff.
3. Run the check. A delegate's "tests pass" does not count.
4. To correct it, continue the session with `--resume`.

A delegate's false claim is common enough to plan for. In one study
45% to 48% of failed agent runs reported success, and a model reading
the transcript separated them poorly
([arXiv 2606.09863](https://arxiv.org/abs/2606.09863)).

## Delegation Plan Template

```markdown
## Delegation Plan
- **Service**: [Gemini CLI / Qwen MCP / Other]
- **Authority**: [read-only / write, and who authorized it]
- **Allowed Paths**: [Files it may change]
- **Command/Call**: [Exact invocation]
- **Input Context**: [Files, data provided]
- **Expected Output**: [Format, content type]
- **Validation Method**: [How to verify correctness]
- **Contingency**: [What to do if delegation fails]
```

## Execution and Integration

**Execute:**
1. Run the delegation with the planned command
2. Capture full output (save to file for audit trail)
3. Log usage metrics (tokens, duration, success/failure)

**Validate:**
- Does output match the expected format?
- Are results factually plausible?
- Do code suggestions compile/lint?
- Are there obvious errors or hallucinations?

**Integrate:**
- Apply results only after validation
- Document what was delegated and the outcome
- Note lessons learned for future delegations

## Collaborative Workflows

For complex tasks requiring both intelligence AND scale:

```
1. Host agent: Define framework, criteria, evaluation rubric
2. Delegate: Process data, extract patterns, generate candidates
3. Host agent: Analyze results, make decisions, provide recommendations
```

**Example - Large Codebase Review:**
1. Host agent: Define architectural principles to evaluate
2. Gemini: Catalog all modules, extract dependency graphs
3. Host agent: Analyze patterns against principles, recommend changes

## Anti-Patterns vs Good Patterns

**Don't Delegate:**
- "Review this code and tell me if it's good" (a verdict, and yours)
- "What's the best architecture for X?" (strategic decision)
- "Fix the bugs in this file" (requires understanding intent)

**Do Delegate:**
- "List all functions in these 50 files" (extraction)
- "Count occurrences of pattern X across codebase" (counting)
- "Generate boilerplate for these 20 endpoints" (templating)
- "List defects in this diff, each with a line and a failing input"
  (second opinion)

A second model's findings are leads. Reproduce each one before acting on
it and keep the verdict. Review by another vendor's model can also make
code worse: in one study it moved a pass rate from 71.6% to 89.7% one
way round and from 91.4% down to 82.8% the other
([arXiv 2607.21656](https://arxiv.org/abs/2607.21656)).
