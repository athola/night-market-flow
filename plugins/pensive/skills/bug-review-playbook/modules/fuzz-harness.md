---
parent_skill: pensive:bug-review-playbook
category: reproduction
estimated_tokens: 1300
progressive_loading: true
---

# Fuzz Harness

For a reviewer who has a parser, decoder or guard and wants inputs that
break it. A fuzz run with no findings means one of two things: the code
is sound, or the harness cannot see. Settle which before spending CPU
time.

## Before the first long run

1. **Plant a bug.** Put a crash behind the entry point and run for a few
   seconds. A harness that misses it is blind. This repository's hook
   fuzzer once reported a clean run because its detector saw none of the
   exceptions a broad handler swallowed.
2. **Measure reach.** Print which lines of the target ran. A harness that
   returns at the first check tests that check. Seed it with inputs that
   get past, and let inputs that reach new lines breed more.
3. **Send only what can arrive.** An input no caller can produce finds
   bugs nobody has. Vary the text, the lengths and the cut points, and
   keep the types a real caller sends.

## Make the bug visible

| Hidden failure | C and C++ | Python |
|----------------|-----------|--------|
| The check reports and carries on | `ASAN_OPTIONS=abort_on_error=1:halt_on_error=1` | Watch exceptions with `sys.monitoring`, since `except Exception` hides them |
| Undefined behavior exits 0 | Build with `-fno-sanitize-recover=all`, or set `UBSAN_OPTIONS=halt_on_error=1:abort_on_error=1` | |
| Reading uninitialized memory | `max_malloc_fill_size=$((1<<30))` in `ASAN_OPTIONS`. Clang fills only the first 4096 bytes by default | |
| A read just past the input | Copy the input to a heap block of exactly its size. A large static buffer hides it | |
| A result that is wrong and does not crash | Compare with a second implementation or the old version | The same |

UBSan does not read `ASAN_OPTIONS`. Skipping `free` makes a harness
faster and needs `detect_leaks=0`, or LeakSanitizer reports every run.

## Make each run count

- **Shrink the limits.** Change a 65536-byte buffer to 16 and the edge
  cases come within reach. Do it on some runs only, because a small limit
  can also hide the ordinary path, and repeat a finding at the real limit.
- **Stay in one process, and reset it.** AFL++ persistent mode is about
  ten times faster by the post's account. Globals, environment and open
  files carry over, so rebuild them each run.
- **Include the source file.** A `.c` file included in the harness gives
  it the static functions, and a `#define` before the include replaces a
  limit.
- **Give a path to code that wants one.** `memfd_create` and
  `/proc/self/fd/N` avoid the disk.
- **Fuzz a disposable copy.** Block processes, sockets and writes outside
  a scratch directory before the target loads.

## From crash to defect

1. Replay it in a fresh process. One that does not repeat came from
   leftover state in the harness.
2. Ask whether a real caller can send it. OSS-Fuzz-Gen's own triage
   marked 70% of 4,835 crashes as false positives.
3. Group by cause. In one experiment 57,142 crashing inputs counted as
   unique were fixed by 9 patches.
4. Cut the input down by hand and commit it. A test replays the saved
   inputs on every run, and the random search stays on demand.

## Two checks that need no expected answers

- **Same meaning, same verdict.** Rewrite one input in every way that
  should not matter and compare the results. Assert the starting case
  first, or a check that rejects nothing passes them all.
- **Ask the real thing.** Where a parser imitates a program, run that
  program on random input in a box and compare. bash settles what bash
  runs.

## Exit Criteria

- [ ] A planted bug was reported, and the run says so
- [ ] The report states the share of the target that was reached
- [ ] Each finding repeats in a fresh process at the real limits
- [ ] Each fixed finding is a saved input that a normal test run replays

## Sources

- Chris Wellons,
  [Tips for more effective fuzz testing with AFL++][wellons]. The
  sanitizer rows were measured with gcc 13 and clang 18.1.3
- OSS-Fuzz-Gen false crashes: [arXiv 2510.02185][fcr]
- Crash counts against bugs: [arXiv 1808.09700][klees]
- Worked example in this repository: `tests/hook_decisions/fuzz.py`

[wellons]: https://nullprogram.com/blog/2025/02/05/
[fcr]: https://arxiv.org/abs/2510.02185
[klees]: https://arxiv.org/abs/1808.09700
