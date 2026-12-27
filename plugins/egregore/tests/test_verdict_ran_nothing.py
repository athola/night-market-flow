"""A run that executed no test is not evidence, whatever it exited with.

Every EMPTY sample was printed by the named runner on a real empty run,
except Go and Jest, whose strings were read in their source.
"""

from __future__ import annotations

import pytest
import verdict

EMPTY = {
    "cargo, filter matches nothing": (
        "running 0 tests\n\ntest result: ok. 0 passed; 0 failed; 0 ignored; "
        "0 measured; 1 filtered out; finished in 0.00s\n"
    ),
    "cargo, only ignored tests": (
        "running 1 test\ntest more::ig ... ignored\n\ntest result: ok. 0 passed; "
        "0 failed; 1 ignored; 0 measured; 1 filtered out; finished in 0.00s\n"
    ),
    "pytest, all deselected behind a wrapper": "1 deselected in 0.00s\n",
    "pytest, all deselected": "====== 1 deselected in 0.01s ======\n",
    "pytest, all skipped": "s    [100%]\n1 skipped in 0.01s\n",
    "pytest, nothing collected": "\nno tests ran in 0.00s\n",
    "unittest": "Ran 0 tests in 0.000s\n\nNO TESTS RAN\n",
    "unittest, all skipped": "Ran 2 tests in 0.000s\n\nOK (skipped=2)\n",
    "node": "\u2139 tests 0\n\u2139 suites 0\n\u2139 pass 0\n\u2139 fail 0\n",
    "go, filter matches nothing": (
        "testing: warning: no tests to run\nPASS\n"
        "ok  \texample.com/a\t0.002s [no tests to run]\n"
    ),
    # `go test` with no package argument streams, and leaves the tag off.
    "go, filter matches nothing in the current package": (
        "testing: warning: no tests to run\nPASS\ncoverage: 0.0% of statements\n"
        "ok  \texample.com/a\t0.002s\n"
    ),
    "go, compiled test binary": "testing: warning: no tests to run\nPASS\n",
    "go, no test files": "?   \texample.com/a\t[no test files]\n",
    "jest --passWithNoTests": "\x1b[1mNo tests found, exiting with code 0\x1b[22m\n",
}

RAN = {
    "cargo, empty doc tests": (
        "running 2 tests\ntest result: ok. 1 passed; 0 failed; 1 ignored\n"
        "running 0 tests\ntest result: ok. 0 passed; 0 failed; 0 ignored\n"
    ),
    "pytest, some deselected": "1 passed, 4 deselected in 0.01s\n",
    "pytest, some skipped": "10 passed, 2 skipped in 0.01s\n",
    "pytest, only an expected failure": "1 skipped, 1 xfailed in 0.01s\n",
    "go, one empty package": (
        "?   \texample.com/a\t[no test files]\nok  \texample.com/b\t0.010s\n"
    ),
    "go, cached": (
        "?   \texample.com/a\t[no test files]\nok  \texample.com/b\t(cached)\n"
    ),
    "go, failure beside an empty package": (
        "?   \texample.com/a\t[no test files]\n--- FAIL: TestB (0.00s)\nFAIL\n"
    ),
    "go, build failure beside an empty package": (
        "?   \texample.com/a\t[no test files]\nFAIL\texample.com/b [build failed]\n"
    ),
    "node, one empty workspace": (
        "\u2139 tests 0\n\u2139 pass 0\n\u2139 tests 2\n\u2139 pass 2\n"
    ),
    "unittest, one empty suite": (
        "Ran 0 tests in 0.000s\n\nNO TESTS RAN\nRan 3 tests in 0.001s\n\nOK\n"
    ),
    "unittest, some skipped": "Ran 12 tests in 0.001s\n\nOK (skipped=2)\n",
    "a command that is not a test runner": "All checks passed!\n",
    "silent command": "",
}


def _read(output: str, exit_code: int = 0, **evidence: str) -> verdict.Objective:
    return verdict.objective_check(evidence, exit_code, output, diff_lines=1, cap=200)


@pytest.mark.parametrize("output", EMPTY.values(), ids=EMPTY.keys())
def test_an_empty_run_that_exits_zero_blocks(output: str) -> None:
    result = _read(output)
    assert not result.ok
    # A retry would ask the implementer for any test the filter matches.
    assert result.blocking
    assert "ran no test" in result.why


@pytest.mark.parametrize("output", RAN.values(), ids=RAN.keys())
def test_a_run_that_executed_something_passes(output: str) -> None:
    assert _read(output).ok


def test_a_matching_string_does_not_rescue_an_empty_run() -> None:
    assert _read(EMPTY["cargo, filter matches nothing"], match="0 failed").blocking


def test_an_empty_run_is_not_a_guard_going_red() -> None:
    """A mistyped node id makes pytest exit 4, and its text can still match.

    It is retried: the red task's job is to write that test, and its
    ``match`` and the green task after it guard what gets written.
    """
    output = "ERROR: not found: t.py::nope\n\nno tests ran in 0.00s\n"
    result = _read(output, exit_code=4, expect="fail", match="ERROR")
    assert not result.ok
    assert not result.blocking
    assert "ran no test" in result.why


def test_a_broken_import_is_still_a_red_guard() -> None:
    """The usual first failing test imports a module nobody has written."""
    assert _read("1 error in 0.13s\n", 2, expect="fail", match="1 error").ok


@pytest.mark.parametrize(("code", "says"), [(124, "did not finish"), (127, "not run")])
def test_a_check_that_reached_no_result_is_not_called_a_failure(
    code: int, says: str
) -> None:
    """The change may have caused the hang, so the attempt is still retried."""
    result = _read("", exit_code=code)
    assert not result.ok
    assert not result.blocking
    assert says in result.why
    assert "neither passed nor failed" in result.why
