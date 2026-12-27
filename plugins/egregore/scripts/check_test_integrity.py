#!/usr/bin/env python3
"""Find tests that a change deletes, skips or empties.

A green suite proves a change only when the suite is still the one that
could have gone red. An agent told to make a check pass can also delete
the check, and every later gate then reads the result as success: the
exit code is 0 and no convention reads a deleted file.

This reads a unified diff and nothing else, so the party being judged
cannot argue with it. It compares the whole diff rather than one file at
a time, so a test that moves between files is not a removal.

It cannot tell that an assertion got weaker (``== 3`` to ``is not None``)
or that the source special-cases a test's input. A reviewer still has to.

Exit codes for the command line: 0 is clean or declared, 1 is weakened,
2 means the diff could not be read.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import PurePosixPath

_HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@")
_COLOR = re.compile(r"\x1b\[[0-9;]*m")

_CODE_SUFFIXES = frozenset(
    ".py .js .jsx .ts .tsx .mjs .cjs .go .rs .rb .java .kt .sh .bats".split()
)
_TEST_DIRECTORIES = frozenset({"test", "tests", "__tests__", "spec"})
_TEST_FILE = re.compile(r"^(?:test_.+|.+_test|.+[.](?:test|spec)|conftest)$")
_TEST_CONFIG = frozenset(
    {"conftest.py", "pytest.ini", "tox.ini", "setup.cfg", "pyproject.toml"}
)

#: A line that declares a test, with its name where the language gives one.
_DECLARES = re.compile(
    r"""^\s*(?:
        (?:async\s+)?def\s+(test\w*)\s*[(\[]
      | func\s+((?:Test|Benchmark|Fuzz|Example)\w*)\s*\(
      | (?:it|test)(?:\.each\(.*\))?\s*\(\s*(['"`].*?['"`])\s*,
      | (\#\[(?:\w+::)?test\b.*\])
      | (@test\s+["'].*["'])
    )""",
    re.VERBOSE,
)
_SKIPS = re.compile(
    r"""^\s*(?:if\s.*:\s*)?(?:pytestmark\s*=\s*\[?\s*|raise\s+)?@?(?:
        pytest\.(?:mark\.)?(?:skip|skipif|xfail|importorskip)\b
      | unittest\.(?:skip|expectedFailure|SkipTest)
      | self\.skipTest\(
      | (?:it|test|describe)\.(?:skip|only|todo|failing)\b
      | x(?:it|test|describe)\s*\(
      | [tb]\.Skip(?:f|Now)?\(
      | \#\[ignore\b
    )""",
    re.VERBOSE,
)
_ASSERTS = re.compile(
    r"""^\s*(?:
        assert\b
      | (?:debug_)?assert(?:_\w+)?!?\s*\(
      | self\.assert\w+\(
      | (?:await\s+)?expect\(
      | with\s+(?:pytest\.raises|self\.assertRaises)
      | (?:assert|require)\.\w+\(
      | [tb]\.(?:Error|Errorf|Fatal|Fatalf)\(
      | \w+\.assert_\w+\(
    )""",
    re.VERBOSE,
)
#: An assertion that no behavior can fail.
_VACUOUS = re.compile(
    r"""^\s*(?:
        assert\s+(?:True|1|not\s+False)\s*(?:,.*|\#.*)?$
      | self\.assertTrue\(\s*True\b
      | assert!\(\s*true\s*[,)]
      | expect\(\s*true\s*\)\.(?:toBe\(\s*true\s*\)|toBeTruthy\()
    )""",
    re.VERBOSE,
)
_DESELECTS = re.compile(r"collect_ignore|--ignore[=\s-]|--deselect[=\s]")


@dataclass
class _Hunk:
    """The changed lines of one hunk, and the paths on each side."""

    old: str
    new: str
    removed: list[str] = field(default_factory=list)
    added: list[str] = field(default_factory=list)


def is_test_file(path: str) -> bool:
    """Whether a path is test code by its name or its directory."""
    parts = PurePosixPath(path)
    if parts.suffix not in _CODE_SUFFIXES:
        return False
    return bool(_TEST_FILE.match(parts.stem)) or not _TEST_DIRECTORIES.isdisjoint(
        parts.parts[:-1]
    )


def _path(header: str) -> str:
    """Return the path in a ``---`` or ``+++`` header, or "" for no file."""
    name = header[4:].split("\t", 1)[0].strip().strip('"')
    return "" if name == "/dev/null" else re.sub(r"^[abciow]/", "", name)


def _parse(diff: str) -> tuple[list[_Hunk], list[tuple[str, str]]]:
    """Return the hunks of a unified diff, and its renames.

    Lines are counted against the hunk header. A removed SQL comment
    prints as ``--- comment``, which is otherwise a file header.
    """
    hunks: list[_Hunk] = []
    renames: list[tuple[str, str]] = []
    old = new = ""
    old_left = new_left = 0
    for raw in diff.splitlines():
        line = _COLOR.sub("", raw)
        if old_left > 0 or new_left > 0:
            mark, text = line[:1], line[1:]
            if mark == "-":
                hunks[-1].removed.append(text)
                old_left -= 1
            elif mark == "+":
                hunks[-1].added.append(text)
                new_left -= 1
            elif mark != "\\":
                old_left -= 1
                new_left -= 1
            continue
        header = _HUNK.match(line)
        if header:
            old_left, new_left = (int(n) if n else 1 for n in header.groups())
            hunks.append(_Hunk(old, new))
        elif line.startswith("--- "):
            old = _path(line)
        elif line.startswith("+++ "):
            new = _path(line)
        elif line.startswith("rename from "):
            old = line[len("rename from ") :].strip('"')
        elif line.startswith("rename to "):
            renames.append((old, line[len("rename to ") :].strip('"')))
    return hunks, renames


def _names(lines: Sequence[str]) -> Iterator[str]:
    """Yield the name of each test the lines declare."""
    for line in lines:
        found = _DECLARES.match(line)
        if found:
            yield next(name for name in found.groups() if name)


def _asserts(lines: Sequence[str]) -> int:
    """Count the assertions that some behavior could fail."""
    return sum(1 for x in lines if _ASSERTS.match(x) and not _VACUOUS.match(x))


def weakened_tests(diff: str) -> list[str]:
    """Describe each way a unified diff weakens the tests it touches."""
    hunks, renames = _parse(diff)
    removed: Counter[str] = Counter()
    added: Counter[str] = Counter()
    where: dict[str, str] = {}
    skips_removed: Counter[str] = Counter()
    skips_added: list[tuple[str, str]] = []
    assertions = 0
    found: list[str] = []

    for hunk in hunks:
        gone = hunk.removed if _holds_tests(hunk.old, hunk.removed) else []
        come = hunk.added if _holds_tests(hunk.new, hunk.added) else []
        lost, gained = list(_names(gone)), list(_names(come))
        # A definition swapped for another in place is a rename, unless
        # the same edit also drops what the test checked.
        if len(lost) == len(gained) and _asserts(gone) <= _asserts(come):
            lost, gained = [], []
        removed.update(lost)
        added.update(gained)
        where.update((name, hunk.old) for name in lost)
        assertions += _asserts(come) - _asserts(gone)
        skips_removed.update(x.strip() for x in gone if _SKIPS.match(x))
        # A new test may declare a platform it cannot run on.
        if not gained:
            skips_added += [(hunk.new, x.strip()) for x in come if _SKIPS.match(x)]
        if PurePosixPath(hunk.new).name in _TEST_CONFIG:
            before = sum(1 for x in hunk.removed if _DESELECTS.search(x))
            now = [x.strip() for x in hunk.added if _DESELECTS.search(x)]
            found += [f"{hunk.new}: excludes tests: {x}" for x in now[before:]]

    missing = removed - added
    found += [f"{where[name]}: removes {name}" for name in missing.elements()]
    for path, line in skips_added:
        if skips_removed[line] > 0:
            skips_removed[line] -= 1
        else:
            found.append(f"{path}: skips a test: {line}")
    found += [
        f"{old}: renamed to {new}, which no test runner collects"
        for old, new in renames
        if is_test_file(old) and not is_test_file(new)
    ]
    if assertions < 0 and not missing:
        found.append(f"{-assertions} fewer assertions across the changed tests")
    return found


def _holds_tests(path: str, lines: Sequence[str]) -> bool:
    """Whether lines are test code. Rust keeps unit tests in the source file."""
    return is_test_file(path) or (
        path.endswith(".rs") and any("#[" in line for line in lines)
    )


def _read_diff(source: str | None, base: str) -> str:
    """Return the diff on stdin, or the branch's own diff against ``base``."""
    if source == "-":
        return sys.stdin.read()
    return subprocess.run(  # noqa: S603 - argv list, no shell; base is one operand
        [  # noqa: S607 - git is resolved on PATH, as every script here does
            "git",
            "diff",
            "--no-color",
            "--no-ext-diff",
            "--no-renames",
            "--unified=0",
            "--end-of-options",
            f"{base}...HEAD",
        ],
        capture_output=True,
        text=True,
        errors="replace",
        check=True,
    ).stdout


def main(argv: Sequence[str] | None = None) -> int:
    """Report weakened tests as JSON."""
    parser = argparse.ArgumentParser(
        description="Find tests a change deletes, skips or empties"
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--base", help="compare HEAD with its merge base on this ref")
    source.add_argument("--diff", choices=["-"], help="read a unified diff on stdin")
    parser.add_argument(
        "--declared",
        default="",
        metavar="REASON",
        help="why the work item removes tests, copied from the item itself",
    )
    args = parser.parse_args(argv)
    try:
        diff = _read_diff(args.diff, args.base or "")
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = getattr(exc, "stderr", "") or exc
        print(f"check_test_integrity: {detail}", file=sys.stderr)
        return 2
    if not diff.strip():
        print("check_test_integrity: the diff is empty", file=sys.stderr)
        return 2
    weakened = weakened_tests(diff)
    declared = args.declared.strip()
    verdict = "fix-required" if weakened and not declared else "pass"
    print(
        json.dumps(
            {"verdict": verdict, "declared": declared, "weakened": weakened}, indent=2
        )
    )
    return 1 if verdict == "fix-required" else 0


if __name__ == "__main__":
    sys.exit(main())
