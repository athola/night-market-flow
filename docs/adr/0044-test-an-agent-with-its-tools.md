# ADR-0044: Test an Agent With Its Tools

**Date**: 2026-12-28
**Status**: Accepted
**Deciders**: Night Market Flow maintainers
**Related**: ADR-0042 (a task judges a skill once)

## Context

Eleven agents pin the small model at low effort. ADR-0042 measured one of
them, `sanctum:commit-agent`, by putting the diff in the prompt and
switching its tools off. About a third of its messages still broke its
format rules. The other ten had never been run against a check.

## Decision

1. **An agent is judged as it is deployed**: the real plugin, `--agent`, its
   own tools and its own model. A trial without tools tests a different
   program.
2. **A script produces the fact, and the model explains it.** Where an
   agent's answer is a number, a status or an address, the agent runs a
   command that prints it. It does not work it out from prose.
3. **A command written in an agent file is run by a test.** Three of the ten
   agents named code that could not run, or data they could not see. A
   root test, `tests/test_documented_commands_run.py`, starts each script
   and module a plugin's docs name, from an unrelated folder.

## What the screen found

Each agent got seeded fixtures and a script that knew the right answer. The
checks and sizes were written down first. "Before" is the committed text.
"After" is the final text on fixtures that no earlier run had used.

| Agent | Before | Cause | After |
|-------|--------|-------|-------|
| `tome:code-searcher` | 0 of 5 | Told to import `tome`, which is not installed where it runs | 5 of 5 |
| `memory-palace:knowledge-navigator` | 4 of 12 | Its search command crashed, and it reported "not found" | 12 of 12 |
| `egregore:sentinel` | 8 of 12 | Named fields the budget file does not have, and compared dates by eye | 12 of 12 |
| `tome:discourse-scanner` | 3 of 5 | Logged page fetches as queries and built addresses from item numbers | 5 of 5 |
| `tome:web-searcher` | 4 of 5 | Could not see the queries it was told to run, so it made up its own | 5 of 5 |
| `abstract:plugin-validator` | 17 of 20 | Its script did not check an agent's `memory` value | 20 of 20 |
| `sanctum:git-workspace-agent` | 18 of 20 | Swapped ahead and behind, printed as two bare numbers | 20 of 20 |
| `conserve:context-optimizer` | 11 of 12 | Counted files by eye | 12 of 12 |
| `parseltongue:python-linter` | 12 of 12 | One example showed the same code as wrong and correct | 12 of 12 |
| `scry:media-recorder` | 6 of 6 | Did not say how to type a double quote in a tape | 6 of 6 |

The searchers did not pass at the first try. After the first round of edits
`code-searcher` had 4 of 5 and `discourse-scanner` 4 of 5, then 2 of 5. All
12 addresses in that last run were real threads. The command had printed
their numbers without the links, and now prints the links.

`commit-agent` was run on 44 unused commits both ways:

| Commit messages | Format and length pass | Credit an AI |
|-----------------|------------------------|--------------|
| Tools off, as in ADR-0042 | 34 of 44 | 0 |
| Tools on, as deployed | 44 of 44 | 44 |
| Tools on, final text, 40 other commits | 39 of 40 | 0 |

The one-third failure rate came from the trial. With its tools the agent
broke none of the 44, and the difference between the two rows is unlikely
to be chance (p = 0.002). The same run showed a defect that the old trial
hid. The harness asks for a `Co-Authored-By` line, and "avoid AI mentions"
lost to that every time. The agent now says that the message carries no such
line even when other instructions ask for one.

## Limits

- The samples are small. No failure in 20 runs still allows a true rate of
  14%, in 12 runs 22%, and in 5 runs 45%.
- Before and after used different fixtures, so the totals are not a paired
  comparison. The claim is that each named cause is gone.
- The context-optimizer check first failed three right answers, where two
  files had equal word counts. It was corrected after the run and both
  rounds were rescored.
- Each scenario asks for one clear task. None tests an agent on a vague
  request or on a repository of real size.
- `web-searcher` with the You.com tool ran on 3 topics and `triz-analyst` on
  2. Each run listed exactly the searches it made, and every address it gave
  had appeared in a result. Neither count supports a rate.

## The sentinel agent was removed

`egregore:sentinel` had no caller, and its work had become one command,
`budget.py status`. The summon loop now runs that command before each skill
call. Its protocol already asked for the check, and its numbered steps had
left it out. Recording a limit had the same defect as the agent: the
instructions named fields the budget file does not have. `budget.py
record-rate-limit` replaces them.
