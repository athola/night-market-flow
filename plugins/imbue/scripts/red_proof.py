#!/usr/bin/env python3
"""Run a change's tests against the code from before the change.

A test that passes on the old code did not see the defect it was written
for. ``iron_law_audit.sh`` reads commit order, and order cannot tell: a
test can be committed first and never have failed.

The changed tests run twice in one scratch worktree, on the old source
and on the new. A test is proof when it fails on the first and passes on
the second. The verdict is about the change and needs one such test,
because a good change also adds controls that pass on both sides ("an
ordinary command is still allowed").

It cannot tell that a test failed for the reason its name gives, so each
proven test is printed with its failure for a reader to judge. A test is
changed when its own body or decorators are. When only fixtures changed,
name the test that reads them with ``--tests``.

pytest only. Without ``--head`` the working tree is judged, uncommitted
and untracked files included. The repository is left as it was.

Exit codes: 0 is proven, or never red with a declared reason; 1 is never
red; 2 is inconclusive, which is never a pass.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import shlex
import signal
import subprocess  # nosec B404 - argument lists only
import sys
import tempfile
from collections.abc import Iterator, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

# By folder: any package named "validators" on the path would hide ours, which
# has no __init__.py.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "validators"))
from iron_law import _is_test_path  # noqa: E402 - path is set above

_DOCS = frozenset({".md", ".rst", ".txt"})
_CONFIGS = ("pyproject.toml", "pytest.ini", "tox.ini", "setup.cfg")

#: Loaded into the test run. It keeps the wanted tests, records each result
#: by node id, and lists the files the run imported, which say whose code was
#: tested.
_PROBE = """\
import json, os, sys

failed, seen = {}, set()
wanted = set(json.loads(os.environ["RED_PROOF_TESTS"]))


def _text(report):
    crash = getattr(report.longrepr, "reprcrash", None)
    return crash.message if crash else str(report.longrepr)


def pytest_collection_modifyitems(config, items):
    # Files are collected whole and picked from here. Given a node id in a
    # file that does not import, pytest stops before it runs any other file.
    chosen = [i for i in items if i.nodeid.split("[")[0] in wanted]
    config.hook.pytest_deselected(items=[i for i in items if i not in chosen])
    items[:] = chosen


def pytest_runtest_logreport(report):
    if report.failed:
        failed.setdefault(report.nodeid, _text(report))
    if report.when == "call" or report.failed:
        seen.add(report.nodeid)


def pytest_collectreport(report):
    if report.failed:
        failed[report.nodeid] = _text(report)


def pytest_sessionfinish():
    files = [getattr(m, "__file__", None) for m in list(sys.modules.values())]
    with open(os.environ["RED_PROOF_OUT"], "w") as out:
        json.dump(
            {
                "failed": failed,
                "seen": sorted(seen),
                "files": [os.path.realpath(f) for f in files if isinstance(f, str)],
            },
            out,
        )
"""


class Inconclusive(Exception):
    """The change could not be judged, and why."""


class _Git:
    """git in one repository, writing any new object to a scratch store."""

    def __init__(self, start: Path, scratch: Path) -> None:
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.root = start
        self.root = Path(self("rev-parse", "--show-toplevel").strip())
        store = self("rev-parse", "--git-path", "objects").strip()
        (scratch / "objects").mkdir()
        self.env["GIT_OBJECT_DIRECTORY"] = str(scratch / "objects")
        self.env["GIT_ALTERNATE_OBJECT_DIRECTORIES"] = str((start / store).resolve())
        self.scratch = scratch

    def __call__(
        self, *args: str, cwd: Path | None = None, index: Path | None = None
    ) -> str:
        done = subprocess.run(  # noqa: S603 - argv list, no shell  # nosec B603 B607
            ["git", "-c", "core.hooksPath=/dev/null", *args],  # noqa: S607 - from PATH
            cwd=cwd or self.root,
            env={**self.env, "GIT_INDEX_FILE": str(index)} if index else self.env,
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
        )
        if done.returncode:
            raise Inconclusive(f"git {args[0]}: {done.stderr.strip()}")
        return done.stdout

    def tree(self, ref: str | None) -> str:
        """Return the tree of ``ref``, or of the working tree for None."""
        if ref is not None:
            return self("rev-parse", "--verify", ref + "^{tree}").strip()
        index = self.scratch / "index"
        self("read-tree", "HEAD", index=index)
        self("add", "-A", index=index)
        return self("write-tree", index=index).strip()

    def changed(self, old: str, new: str, kinds: str) -> list[str]:
        """Return the paths that differ between two trees."""
        listed = self(
            *("diff-tree", "-r", "-z", "--name-only", "--no-renames"),
            *(f"--diff-filter={kinds}", old, new),
        )
        return [name for name in listed.split("\0") if name]


def _tests(source: str) -> Iterator[tuple[str, str]]:
    """Yield the pytest name and the syntax tree of each test in a module."""

    def walk(body: Sequence[ast.stmt], prefix: str) -> Iterator[tuple[str, str]]:
        for node in body:
            if isinstance(node, ast.ClassDef):
                yield from walk(node.body, f"{prefix}{node.name}::")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name.startswith("test"):
                    yield prefix + node.name, ast.dump(node)

    try:
        yield from walk(ast.parse(source).body, "")
    except SyntaxError as exc:
        raise Inconclusive(f"a test file does not parse: {exc}") from exc


def _changed_tests(git: _Git, old: str, new: str) -> list[str]:
    """Return ``path::name`` for each test the change adds or edits."""
    before = set(git("ls-tree", "-r", "-z", "--name-only", old).split("\0"))
    found = []
    for path in git.changed(old, new, "AM"):
        name = PurePosixPath(path)
        if name.suffix != ".py" or not (
            name.name.startswith("test_") or name.stem.endswith("_test")
        ):
            continue
        was = dict(_tests(git("show", f"{old}:{path}"))) if path in before else {}
        now = dict(_tests(git("show", f"{new}:{path}")))
        found += [f"{path}::{test}" for test in now if now[test] != was.get(test)]
    return found


def _project(root: Path, test: str) -> Path:
    """Return the nearest directory above a test that configures pytest."""
    for folder in (root / test.split("::", maxsplit=1)[0]).parents:
        if folder == root or any((folder / name).is_file() for name in _CONFIGS):
            return folder
    raise Inconclusive(f"{test} is outside the repository")


def _run_to_the_end(
    command: list[str], folder: Path, env: dict[str, str], timeout: int
) -> str:
    """Run a command and return what it printed, leaving no process behind.

    ``uv run pytest`` is two processes. Killing uv alone left pytest running
    for minutes in a folder that was already deleted.
    """
    with subprocess.Popen(  # noqa: S603 - caller's runner, no shell  # nosec B603
        command,
        cwd=folder,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        start_new_session=True,
    ) as running:
        try:
            return running.communicate(timeout=timeout)[0]
        except BaseException:
            if hasattr(os, "killpg"):
                os.killpg(running.pid, signal.SIGKILL)
            else:  # Windows has no process groups to signal
                running.kill()
            raise


class _Runner:
    """Runs tests in the scratch worktree and says what each one did."""

    def __init__(self, git: _Git, work: Path, command: str, timeout: int) -> None:
        self.git, self.work, self.timeout = git, work, timeout
        self.command = shlex.split(command)
        self.probe = git.scratch / "probe"
        self.probe.mkdir()
        (self.probe / "red_proof_probe.py").write_text(_PROBE, encoding="utf-8")

    def failures(self, tests: Sequence[str]) -> dict[str, str | None]:
        """Return each test's first failure, or None for one that passed."""
        projects: dict[Path, list[str]] = {}
        for test in tests:
            projects.setdefault(_project(self.work, test), []).append(test)
        found: dict[str, str | None] = {}
        for folder, group in projects.items():
            found.update(self._run(folder, group))
        return found

    def _run(self, folder: Path, tests: list[str]) -> dict[str, str | None]:
        prefix = folder.relative_to(self.work).as_posix() + "/"
        prefix = "" if prefix == "./" else prefix
        out = self.git.scratch / "result.json"
        out.unlink(missing_ok=True)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.pop("VIRTUAL_ENV", None)
        env["RED_PROOF_OUT"] = str(out)
        names = [test[len(prefix) :] for test in tests]
        env["RED_PROOF_TESTS"] = json.dumps(names)
        # Python trusts a .pyc by size and whole-second mtime. The two sources
        # are written within a second, and a one-word fix keeps the size.
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        paths = [str(self.probe), env.get("PYTHONPATH", "")]
        env["PYTHONPATH"] = os.pathsep.join(filter(None, paths))
        options = [
            *("-p", "red_proof_probe", "-p", "no:cacheprovider", "-q"),
            *("--continue-on-collection-errors", "--rootdir", str(folder)),
            *("--basetemp", str(self.git.scratch / "pytest")),
        ]
        modules = dict.fromkeys(name.split("::", maxsplit=1)[0] for name in names)
        command = [*self.command, *options, *modules]
        try:
            printed = _run_to_the_end(command, folder, env, self.timeout)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise Inconclusive(f"the test runner did not finish: {exc}") from exc
        if not out.is_file():
            tail = printed.strip()[-400:]
            raise Inconclusive(f"the test runner reported nothing: {tail}")
        result = json.loads(out.read_text(encoding="utf-8"))
        self._refuse_other_code(result["files"])
        return {test: _failure(name, result) for test, name in zip(tests, names)}

    def _refuse_other_code(self, files: list[str]) -> None:
        """Stop when the run imported the repository instead of the worktree."""
        root = os.path.realpath(self.git.root)
        ours = [
            os.path.relpath(name, root)
            for name in files
            if name.startswith(root + os.sep)
            and not name.startswith(os.path.realpath(self.work) + os.sep)
            and "site-packages" not in name
        ]
        if ours:
            raise Inconclusive(
                "the run imported the working tree, so the old code was not "
                f"tested: {', '.join(ours[:3])}"
            )


def _failure(test: str, result: dict[str, Any]) -> str | None:
    """Return why a test failed, or None when every case of it passed."""
    parts = test.split("::")
    parents = {"::".join(parts[:end]) for end in range(1, len(parts))}
    for node, message in result["failed"].items():
        if node.split("[")[0] == test or node in parents:
            return " ".join(message.split())[:300]
    if not any(node.split("[")[0] == test for node in result["seen"]):
        raise Inconclusive(f"{test} was not run (skipped, or not collected)")
    return None


def judge(
    git: _Git, args: argparse.Namespace, work: Path
) -> tuple[str, dict[str, Any]]:
    """Return the verdict on a change and the tests behind it."""
    fork = git("merge-base", "--end-of-options", args.base, args.head or "HEAD").strip()
    old, new = git.tree(fork), git.tree(args.head)
    changed = git.changed(old, new, "AMD")
    tests = args.tests or _changed_tests(git, old, new)
    if not tests:
        raise Inconclusive("no changed test to run (see --tests)")

    git("worktree", "add", "-q", "--detach", str(work), fork)
    try:
        support = [name for name in changed if _is_test_path(name)]
        kept = [name for name in git.changed(old, new, "AM") if _is_test_path(name)]
        for name in set(support) - set(kept):
            (work / name).unlink()
        if kept:
            names = "\0".join(f":(literal){name}" for name in kept)
            listing = git.scratch / "paths"
            listing.write_text(names, encoding="utf-8")
            source = (f"--pathspec-from-file={listing}", "--pathspec-file-nul", new)
            git("checkout", "-q", *source, cwd=work)
        run = _Runner(git, work, args.runner, args.timeout)
        before = run.failures(tests)
        git("read-tree", "--reset", "-u", new, cwd=work)
        after = run.failures(tests)
    finally:
        git("worktree", "remove", "--force", str(work))

    detail: dict[str, Any] = {
        "proven": [
            {"test": test, "fails_with": why}
            for test, why in before.items()
            if why is not None and after[test] is None
        ],
        "already_passed": [test for test, why in before.items() if why is None],
        "still_failing": [
            {"test": test, "fails_with": why}
            for test, why in after.items()
            if why is not None
        ],
    }
    if detail["proven"]:
        return "proven", detail
    if detail["still_failing"]:
        detail["reason"] = "the changed tests fail on the new code too"
        return "inconclusive", detail
    if all(_is_test_path(n) or PurePosixPath(n).suffix in _DOCS for n in changed):
        detail["reason"] = "only tests and docs changed"
        return "inconclusive", detail
    detail["reason"] = "every changed test also passes on the old code"
    return "never-red", detail


def main(argv: Sequence[str] | None = None) -> int:
    """Print the verdict as JSON."""
    parser = argparse.ArgumentParser(
        description="Run a change's tests against the code from before it"
    )
    parser.add_argument("--base", required=True, help="the ref the change forked from")
    parser.add_argument("--head", help="the changed ref (default: the working tree)")
    parser.add_argument(
        "--runner",
        default=f"{shlex.quote(sys.executable)} -m pytest",
        help='how to start pytest, such as "uv run pytest"',
    )
    parser.add_argument("--tests", nargs="+", metavar="PATH::TEST", help="run these")
    parser.add_argument("--timeout", type=int, default=600, help="seconds for each run")
    parser.add_argument(
        "--declared",
        default="",
        metavar="REASON",
        help="why no test could fail before, as for a refactor",
    )
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="red-proof-") as folder:
        scratch = Path(folder).resolve()
        try:
            verdict, detail = judge(_Git(Path.cwd(), scratch), args, scratch / "work")
        except Inconclusive as exc:
            verdict, detail = "inconclusive", {"reason": str(exc)}
    declared = args.declared.strip()
    print(json.dumps({"verdict": verdict, "declared": declared, **detail}, indent=2))
    if verdict == "never-red":
        return 0 if declared else 1
    return 0 if verdict == "proven" else 2


if __name__ == "__main__":
    # Without this a SIGTERM ends Python before the worktree is removed.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
