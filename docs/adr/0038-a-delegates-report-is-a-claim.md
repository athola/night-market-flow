# ADR-0038: A Delegate's Report Is a Claim

**Date**: 2026-12-27
**Status**: Accepted
**Deciders**: Night Market Flow maintainers
**Related**: ADR-0037 (verdict discipline),
`Skill(conjure:delegation-core)`, `Skill(conjure:antigravity-delegation)`,
`plugins/conjure/scripts/delegation_envelope.py`,
`plugins/conjure/scripts/delegation_workspace.py`

## Context

The maintainer asked what [antigravity-cli-skills][source] could improve
in conjure and the other plugins. It is one skill and a PowerShell script
that hand a bounded task to Google's Antigravity CLI.
Its rules are to name the files a delegate may touch, to give it no more
authority than the user did, to read stderr for refused actions even at
exit 0, and to check the work yourself.

[source]: https://github.com/chetan-varma-1/antigravity-cli-skills

Conjure had none of those. It sent a prompt, looked at the exit code and
whether stdout was empty, and returned the text.

## What was measured

agy 1.6.4 and Claude Code 2.1.358, on 2026-12-27, in scratch directories.

| Case | Result |
|------|--------|
| `agy -p` with no flags, asked to edit and to run `touch` | Did both, unasked |
| `agy` write mode, asked for a command | Exit 0, `SUCCESS`, empty response, nothing done |
| `claude -p`, asked for a file write | Exit 0, `subtype: success`, no file |
| `agy --mode plan` | An instruction to the model. It still wrote plan files under `~/.gemini` |
| `agy` with deny rules, told to write | Refused, in a subagent as well. The refusal is missing from `denied_actions` |
| `agy` with deny rules only, asked for a file in the home directory | Read it and returned the content. `allowNonWorkspaceAccess: false` refused it |
| `claude --tools=Read,Grep,Glob` | Connectors that write stayed reachable until `--strict-mcp-config` |
| Either CLI, prompt starting with `/usage` | Ran as a command of the CLI |
| `agy login --status` on 1.2.12 | Unknown subcommand |

## Decision

1. **Read the CLI's own report.** A provider that prints one is run with
   JSON output. A refusal with no answer is a failure.
2. **Authority is stated and enforced by flags.** `--read-only` and
   `--write` map to flags a provider declares. One that has no known flag
   refuses the request.
3. **The caller measures.** Git status before and after a run gives the
   changed files. The result informs and never flips the verdict, because
   git cannot say who made an edit.
4. **Antigravity is a provider and is read-only by default.** The
   automatic chain has no path to write access, and a read-only run is
   refused files in the home directory.
5. **The prompt is a contract.** `handoff-patterns.md` asks for the task,
   paths, authority, evidence and the check the caller will run. attune
   and egregore repeat the last part where they accept delegated work.
6. **The watchdog names refused tools** when it stops relaunching.

## Consequence for default delegation

attune and egregore delegate execution work to the first provider that is
installed and signed in. On a machine where `agy` is the only one, that
work now goes to Google under the user's account, and each run saves a
conversation there. Set `CONJURE_DELEGATION=off` to keep work local.

## What the evidence says

| Finding | Source |
|---------|--------|
| 45% to 48% of failed agent runs claimed success, and LLM judges separated them at an AUROC of 0.65 or less | [arXiv 2606.09863](https://arxiv.org/abs/2606.09863) |
| Asking for a delegation contract took changed-file lists from 7% to 93% of reports, for 13% more tokens | [arXiv 2606.17099](https://arxiv.org/abs/2606.17099) |
| Review by another vendor's model raised one pass rate from 71.6% to 89.7% and lowered another from 91.4% to 82.8% | [arXiv 2607.21656](https://arxiv.org/abs/2607.21656) |
| Exit fields report that the run completed and not that the goal was met. A maintainer suggests gating on `permission_denials` | [claude-code #76867](https://github.com/anthropics/claude-code/issues/76867) |

## Considered and not built

| Idea | Why not |
|------|---------|
| The source's `plan` mode for reviews | It is not enforced. Deny rules are |
| Its `auto` mode, or skipping permissions | A delegate that needs commands can leave them to the caller |
| Choosing a model from `agy models` | The list is per account. The CLI's own default applies |
| Checking `agy usage` before each run | It costs a process per call, and no flow here gates on quota yet |
| Failing a read-only run when files changed | Another process may have changed them |
| Reverting what a delegate should not have changed | It could discard the operator's own edits |
| Turning off slash commands for `glm` | The flag also drops skills, and glm users may rely on them |
| Access flags for gemini, qwen, muse and opencode | None was measured. Refusing is accurate until one is |
| A War Room seat for Antigravity | No measured need, and each seat adds a call to every full council |

## Limits

- The provider contract holds for agy 1.6.4. The CLI changed its default
  mode and added commands within a few minor versions.
- The codex sandbox flags come from its documentation. It was not
  installed here.
- `agy login --status` was only seen signed in.
- Whether session deny rules merge with a user's saved ones or replace
  them was not measured. A saved deny rule might not apply in a run.
- `allowNonWorkspaceAccess: false` does not cover `/tmp`. A read-only run
  opened a file there, outside its workspace.
- Git does not see ignored files or paths outside the repository.
- An empty refusal list proves nothing. Read the diff.
- The skill and handoff text was not tested for its effect on behavior.
  The router suite has no labeled prompt for the new skill.
