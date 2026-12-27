# ADR-0039: A Fuzzer Must Prove It Can See

**Date**: 2026-12-27
**Status**: Accepted
**Deciders**: Night Market Flow maintainers
**Related**: ADR-0036 (hook bypass), ADR-0037 (verdict discipline),
`tests/hook_decisions/fuzz.py`, `tests/test_guard_command_forms.py`,
`Skill(pensive:bug-review-playbook)` module `fuzz-harness`

## Context

The maintainer asked what Chris Wellons' [AFL++ tips][post] could improve
in this repository. The post is about C programs. Its argument carries
over: a fuzzer finds only what its harness makes visible. The harness
deserves more care than the CPU time.

[post]: https://nullprogram.com/blog/2025/02/05/

The hooks are where that matters here. A hook that raises exits 1 and
Claude Code continues. A hook that catches everything exits 0. Either way
a guard that crashed looks like a guard that agreed.

## What was found

| Method | Finding |
|--------|---------|
| Fuzzing hooks in-process | Half an emoji lost a captured web page, a telemetry row and a queued research prompt |
| | `noqa_guard` skipped its check for a path with a null byte or half an emoji |
| | Two hooks printed a traceback for an overlong file name |
| Forty spellings of one denied command | The package guard missed nine. The commit guards missed backticks and function bodies |
| Reading the parser afterward | A quoted `&&` in a heredoc message ended the message, and the emoji guard missed the rest |
| | `pip install $PKG` asked the registry for a package named `$PKG` |
| Random commands in a real bash | A few rare forms remain, listed under Limits |

The first version of the detector reported no swallowed exceptions at
all. CPython gives the start of an exception handler no line number, and
the code looked for one. A planted bug exposed it.

## Decision

1. **Plant bugs before every campaign.** The runner fuzzes a hook with
   three known bugs and one correct handler, and exits 2 when it misses a
   bug or reports the handler.
2. **Report reach.** A hook that ran under half of its lines is named in
   the output, because "no findings" says little about it.
3. **Fuzz what can arrive.** Payload types follow the harness. Text,
   transcripts and tool responses vary.
4. **Replay in CI, search on demand.** Saved inputs run in every test
   run. `make fuzz-hooks` does the random search.
5. **One parser for shell commands.** The package guard reads commands
   through `leyline.shell_command` and has no splitter of its own.
6. **Clean text where it enters.** `storable` turns half an emoji into
   `?` as a memory-palace hook reads its input.

## Where the post needs a note

- It says to set UBSan up the same way as ASan. UBSan reads
  `UBSAN_OPTIONS`, and without it a finding exits 0.
- `detect_stack_use_after_return` is already on in gcc 13 and clang
  18.1.3.
- Skipping `free` needs `detect_leaks=0`, or LeakSanitizer reports it.

## Considered and not built

| Idea | Why not |
|------|---------|
| AFL++ or Atheris as a dependency | The hooks are standard-library Python and `sys.monitoring` was enough |
| Random fuzzing in CI | A red build that nobody's change caused teaches people to ignore red |
| Type checks for payloads the harness cannot send | A prototype found 34 crash sites, mostly these. No caller sends them |
| A fuzzing skill | A module under `bug-review-playbook` reaches the same reader without a new listing entry |
| Fuzzing the shell hooks | The interpreter hooks used here are Python's |

## Limits

- The runner refuses processes, so code behind a `git` call is not
  reached. In a 20-second campaign 28 of the hooks stayed at half
  their lines or less, `precommit_gate` lowest at 3%.
- The parser does not follow a command in a parameter default
  (`${X:-git commit}`), one glued to an empty expansion (`$()git`), or a
  script file.
- The vow hooks warn by default. These fixes change what they notice.
- The C claims come from small local programs and two compilers.
- The new guidance was not tested for its effect on a reviewer.
