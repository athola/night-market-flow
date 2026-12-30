---
name: challenge
description: Presents adaptive codebase challenge questions with multiple-choice and trace exercises. Use when testing contributor knowledge of the codebase.
---

# Run Gauntlet Challenge

Present challenges from the knowledge base and evaluate answers.

## When NOT To Use

- The knowledge base does not exist yet (use `gauntlet:extract`)
- A staged path for a new contributor (use `gauntlet:onboard`)

## Challenge Sources

`scripts/challenge_engine.py` draws from one of three sources:

- `--source knowledge` (default): an entry from
  `.gauntlet/knowledge.json`, weighted by the developer's progress
- `--source bank`: a problem from the shipped problem bank, narrowed
  with `--category` and `--difficulty`, and varied so its answer
  cannot be memorised
- `--source graph`: an impact or dependency question about a real
  call edge in `.gauntlet/graph.db`

The bank variation goes through the in-loop provider inside Claude
Code and the Anthropic API outside it (issue #464). The script calls
`register_in_loop_provider_if_inside_claude_code()` in its own process,
so no setup step is needed.

## Steps

1. **Load state**: read `.gauntlet/knowledge.json` and developer
   progress

2. **Check for pending challenge**: if
   `.gauntlet/state/pending_challenge.json` exists, evaluate the
   developer's most recent message as an answer before generating
   a new one

3. **Generate challenge**: run
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/challenge_engine.py" .gauntlet`
   with the source that fits: the default for codebase knowledge, a
   `--source bank --category <name>` for practice problems, or
   `--source graph` once a graph has been built. Add
   `--developer "$(git config user.email)"`, so selection reads the
   history step 6 writes. Save the JSON to a scratch file, never to
   `pending_challenge.json`, which belongs to the commit gate

4. **Present challenge**: show the question alone. The JSON also holds
   the answer, its context and a hint. Ask for three things: the
   answer, the reason for it, and whether the developer is sure or
   unsure. "I don't know" is a useful answer and beats a guess.
   Then wait

5. **Judge the reason**: before revealing anything, check that the
   stated reason supports the answer. If it would fit another option
   as well, the answer is right for the wrong reason

6. **Score and record**: one command does both. Its first answer to a
   challenge is the one that counts

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/answer_evaluator.py" \
     <challenge.json> "<answer>" --record .gauntlet --confidence sure
   ```

   Add `--withhold guess`, `--withhold hint` or `--withhold reason`
   when the answer was a guess, followed a hint, or had a reason that
   does not support it. Leave `--confidence` out if none was stated

7. **For a pre-commit gate challenge**: use the command below instead.
   It records the answer too, and a pass writes the one-time token
   that releases the commit of the staged files. Under `--gate` the
   script scores `.gauntlet/state/pending_challenge.json` and ignores
   the file argument. It takes `--confidence` and `--withhold` as well

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/answer_evaluator.py" \
     .gauntlet/state/pending_challenge.json "<answer>" --gate
   ```

8. **On fail**: show the correct answer with its explanation, then
   present a new challenge. The missed entry comes back for a retest
   after at least 12 hours, as a different question type unless
   `--type` is given

## Scoring

| Result | Score | Streak |
|--------|-------|--------|
| Pass | 1.0 | +1 |
| Partial | 0.5 | reset |
| Fail | 0.0 | reset |
| Pass with credit withheld | 0.0 | reset |
| Retry of the same challenge | not scored | unchanged |

## Retention

An answer given minutes after the explanation measures reading, so
only a pass at least 12 hours after the last exposure moves an entry
forward. `/gauntlet-progress` reports where each entry stands:

| Status | Meaning | Comes back |
|--------|---------|------------|
| untested | Never asked. Says nothing about strength | Favored in selection |
| open | Last scored answer earned no credit | 12 hours after last exposure |
| retesting | One cold pass | 7 days later |
| holding | Two or more cold passes | 30 days later |

The evidence for this, and its limits, are in
`docs/adr/0035-knowledge-is-measured-cold.md`.

## Exit Criteria

- [ ] `.gauntlet/knowledge.json` exists and is readable before a
  challenge is generated; if missing, the skill surfaces the error
  and suggests running `gauntlet:extract`
- [ ] Each answer appears in `.gauntlet/progress/<developer>.json`,
  written by `answer_evaluator.py`, with credit withheld for a guess,
  a hint or an unsupported reason
- [ ] No hint or answer is shown before the first answer is given,
  unless the developer asks for a hint
- [ ] `.gauntlet/state/pending_challenge.json` is evaluated before
  generating a new challenge when it exists; the file is removed
  or updated after evaluation
- [ ] A `--source bank` or `--source graph` request yields a challenge
  from that source, or the script's error naming what is missing
- [ ] On fail, the correct answer and explanation are shown before
  the next challenge is presented (not skipped silently)
- [ ] On a pass from the pre-commit gate,
  `.gauntlet/state/pass_token.json` exists and names the staged set,
  so the retried commit is released
