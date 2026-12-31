---
name: onboard
description: Guides a new developer through five staged challenge sets covering architecture, domain, patterns, and hardening. Use when onboarding contributors.
---

# Guided Onboarding

Walk a new developer through the codebase in structured stages.

## When NOT To Use

- Ad-hoc questions outside a staged path (use `gauntlet:challenge`)
- The knowledge base does not exist yet (use `gauntlet:extract`)

## Stages

| Stage | Focus | Categories | Difficulty |
|-------|-------|------------|------------|
| 1 | Big picture | architecture, data_flow | 1-2 |
| 2 | Core domain | business_logic | 2-3 |
| 3 | Interfaces | api_contract, data_flow | 3 |
| 4 | Patterns | pattern, dependency | 3-4 |
| 5 | Hardening | error_handling, business_logic | 4 |

## Steps

1. Load onboarding progress from `.gauntlet/state/onboarding.json`, an
   object keyed by developer email holding `current_stage`, `answered`
   and `passed` for that stage. Start at stage 1 when it is absent.
   `--stage N` sets the stage and `--reset` returns to stage 1, both
   with zeroed counts
2. Show current stage and progress summary
3. Present 5 challenges from current stage, each drawn with that
   stage's categories and difficulty:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/challenge_engine.py" .gauntlet \
     --developer "$(git config user.email)" \
     --categories architecture data_flow --min-level 1 --max-level 2
   ```
4. Score and record each answer with the command in step 6 of
   `Skill(gauntlet:challenge)`. Give a hint only when asked, and add
   `--withhold hint` to that answer
5. Track mastery: an entry is mastered once it is in the
   `holding_entries` list, meaning two passes at least 12 hours apart

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/progress_tracker.py" .gauntlet \
     --developer "$(git config user.email)" --format json
   ```

6. Check advancement (80% across 10+ challenges)
7. Save the stage and counts to the same file, then report progress

## Graduation

After stage 5, the developer enters the regular gauntlet.
Answer history carries over.

## Exit Criteria

- [ ] Onboarding progress persists across invocations: current stage
  and challenge count survive session restarts and are loaded at
  Step 1
- [ ] Advancement to the next stage requires 80% correct across 10+
  challenges in the current stage; partial completion does not
  advance
- [ ] An entry is called mastered only once its status is `holding`.
  Two passes in one sitting do not count
- [ ] After Stage 5 completion, the developer's answer history
  carries over into the regular gauntlet challenge pool without
  loss
