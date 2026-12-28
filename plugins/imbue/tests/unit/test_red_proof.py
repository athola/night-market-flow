"""red_proof runs a change's tests against the code from before the change."""

from __future__ import annotations

import io
import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts import red_proof

IMBUE = next(p for p in Path(__file__).resolve().parents if p.name == "imbue")
SCRIPT = IMBUE / "scripts" / "red_proof.py"
RUNNER = f"{sys.executable} -m pytest"

OLD = "def total(items):\n    return len(items)\n"
NEW = "def total(items):\n    return sum(items)\n"
REAL = "from shop import total\n\ndef test_adds():\n    assert total([2, 3]) == 5\n"
#: Checks something true of both versions, so it never saw the bug.
BLIND = "from shop import total\n\ndef test_empty():\n    assert total([]) == 0\n"


def _git(repo: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def _write(repo: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def _commit(repo: Path, files: dict[str, str]) -> None:
    _write(repo, files)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "change")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    config = '[tool.pytest.ini_options]\npythonpath = ["."]\n'
    _commit(root, {"pyproject.toml": config, "shop.py": OLD})
    return root


def _prove(repo: Path, *args: str, **env: str) -> tuple[int, dict]:
    printed = io.StringIO()
    # Each case starts pytest twice; loading no other plugin halves that.
    env = {"PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", **env}
    before = Path.cwd()
    os.chdir(repo)
    try:
        with patch.dict(os.environ, env), redirect_stdout(printed):
            code = red_proof.main(["--runner", RUNNER, *args])
    finally:
        os.chdir(before)
    return code, json.loads(printed.getvalue())


def _names(entries: list) -> list[str]:
    return [e["test"] if isinstance(e, dict) else e for e in entries]


def test_a_test_that_fails_on_the_old_code_is_proof(repo: Path) -> None:
    _commit(repo, {"shop.py": NEW, "tests/test_shop.py": REAL})
    code, report = _prove(repo, "--base", "HEAD^")
    assert (code, report["verdict"]) == (0, "proven")
    assert _names(report["proven"]) == ["tests/test_shop.py::test_adds"]
    assert "assert 2 == 5" in report["proven"][0]["fails_with"]


def test_a_change_whose_tests_all_passed_before_is_reported(repo: Path) -> None:
    _commit(repo, {"shop.py": NEW, "tests/test_shop.py": BLIND})
    code, report = _prove(repo, "--base", "HEAD^")
    assert (code, report["verdict"]) == (1, "never-red")
    assert report["already_passed"] == ["tests/test_shop.py::test_empty"]


def test_one_real_test_carries_a_control_beside_it(repo: Path) -> None:
    both = REAL + "\ndef test_empty():\n    assert total([]) == 0\n"
    _commit(repo, {"shop.py": NEW, "tests/test_shop.py": both})
    code, report = _prove(repo, "--base", "HEAD^")
    assert code == 0
    assert report["already_passed"] == ["tests/test_shop.py::test_empty"]


def test_an_untouched_test_is_not_run(repo: Path) -> None:
    _commit(repo, {"tests/test_shop.py": BLIND})
    both = BLIND + "\ndef test_adds():\n    assert total([2, 3]) == 5\n"
    _commit(repo, {"shop.py": NEW, "tests/test_shop.py": both})
    _, report = _prove(repo, "--base", "HEAD^")
    assert _names(report["proven"]) == ["tests/test_shop.py::test_adds"]
    assert report["already_passed"] == []


def test_a_test_in_a_class_is_found(repo: Path) -> None:
    text = (
        "from shop import total\n\nclass TestTotal:\n"
        "    def test_adds(self):\n        assert total([2, 3]) == 5\n"
    )
    _commit(repo, {"shop.py": NEW, "tests/test_shop.py": text})
    _, report = _prove(repo, "--base", "HEAD^")
    assert _names(report["proven"]) == ["tests/test_shop.py::TestTotal::test_adds"]


def test_a_parametrized_test_is_proof_when_one_case_fails(repo: Path) -> None:
    text = (
        "import pytest\nfrom shop import total\n\n"
        '@pytest.mark.parametrize("items,want", [([], 0), ([4], 4)])\n'
        "def test_total(items, want):\n    assert total(items) == want\n"
    )
    _commit(repo, {"shop.py": NEW, "tests/test_shop.py": text})
    code, report = _prove(repo, "--base", "HEAD^")
    assert code == 0
    assert _names(report["proven"]) == ["tests/test_shop.py::test_total"]


def test_a_test_that_also_fails_on_the_new_code_proves_nothing(repo: Path) -> None:
    wrong = REAL.replace("== 5", "== 6")
    _commit(repo, {"shop.py": NEW, "tests/test_shop.py": wrong})
    code, report = _prove(repo, "--base", "HEAD^")
    assert (code, report["verdict"]) == (2, "inconclusive")
    assert _names(report["still_failing"]) == ["tests/test_shop.py::test_adds"]


def test_a_new_module_does_not_hide_the_other_files(repo: Path) -> None:
    """One file that cannot import on the old code must not stop the run."""
    files = {
        "cart.py": "SIZE = 3\n",
        "shop.py": NEW,
        "tests/test_cart.py": (
            "from cart import SIZE\n\ndef test_size():\n    assert SIZE == 3\n"
        ),
        "tests/test_shop.py": BLIND,
    }
    _commit(repo, files)
    code, report = _prove(repo, "--base", "HEAD^")
    assert code == 0
    assert _names(report["proven"]) == ["tests/test_cart.py::test_size"]
    assert "cart" in report["proven"][0]["fails_with"]
    assert report["already_passed"] == ["tests/test_shop.py::test_empty"]


def test_new_fixture_files_are_there_on_the_old_code(repo: Path) -> None:
    text = (
        "import json\nfrom pathlib import Path\nfrom shop import total\n\n"
        "def test_adds():\n"
        '    case = json.loads((Path(__file__).parent / "case.json").read_text())\n'
        "    assert total(case) == 5\n"
    )
    files = {"shop.py": NEW, "tests/test_shop.py": text, "tests/case.json": "[2, 3]"}
    _commit(repo, files)
    _, report = _prove(repo, "--base", "HEAD^")
    assert "assert 2 == 5" in report["proven"][0]["fails_with"]


def test_a_new_fixture_can_be_proof_when_its_test_is_named(repo: Path) -> None:
    text = (
        "import json\nfrom pathlib import Path\nfrom shop import total\n\n"
        "def test_cases():\n"
        '    for path in (Path(__file__).parent / "cases").glob("*.json"):\n'
        "        case = json.loads(path.read_text())\n"
        '        assert total(case["in"]) == case["out"]\n'
    )
    _commit(repo, {"tests/test_shop.py": text})
    case = '{"in": [2, 3], "out": 5}'
    _commit(repo, {"shop.py": NEW, "tests/cases/adds.json": case})
    assert _prove(repo, "--base", "HEAD^")[0] == 2
    code, report = _prove(
        repo, "--base", "HEAD^", "--tests", "tests/test_shop.py::test_cases"
    )
    assert code == 0, report


def test_projects_in_one_repository_are_judged_together(repo: Path) -> None:
    """A fix in one project can be guarded by a test in another."""
    config = '[tool.pytest.ini_options]\npythonpath = ["."]\n'
    _commit(repo, {"plugins/a/pyproject.toml": config, "plugins/a/lib.py": "X = 1\n"})
    files = {
        "shop.py": NEW,
        "plugins/a/tests/test_lib.py": (
            "from lib import X\n\ndef test_x():\n    assert X == 1\n"
        ),
        "tests/test_shop.py": REAL,
    }
    _commit(repo, files)
    code, report = _prove(repo, "--base", "HEAD^")
    assert code == 0
    assert _names(report["proven"]) == ["tests/test_shop.py::test_adds"]
    assert report["already_passed"] == ["plugins/a/tests/test_lib.py::test_x"]


def test_uncommitted_and_untracked_work_is_judged(repo: Path) -> None:
    _write(repo, {"shop.py": NEW, "tests/test_shop.py": REAL})
    before = _git(repo, "status", "--porcelain", "-uall")
    objects = _git(repo, "count-objects")
    code, _ = _prove(repo, "--base", "HEAD")
    assert code == 0
    assert _git(repo, "status", "--porcelain", "-uall") == before
    assert _git(repo, "count-objects") == objects
    assert len(_git(repo, "worktree", "list").splitlines()) == 1


def test_the_fork_point_is_compared_and_not_the_tip_of_the_base(repo: Path) -> None:
    """Work merged to the base since the fork is not this branch's change."""
    _git(repo, "checkout", "-q", "-b", "feature")
    _commit(repo, {"shop.py": NEW, "tests/test_shop.py": REAL})
    _git(repo, "checkout", "-q", "main")
    _commit(repo, {"shop.py": NEW})
    _git(repo, "checkout", "-q", "feature")
    assert _prove(repo, "--base", "main")[0] == 0


def test_a_run_that_imports_the_working_tree_is_not_trusted(repo: Path) -> None:
    """An editable install points at the new code whatever is checked out."""
    conftest = f"import sys\nsys.path.insert(0, {str(repo)!r})\n"
    config = "[tool.pytest.ini_options]\n"
    files = {
        "pyproject.toml": config,
        "shop.py": NEW,
        "tests/conftest.py": conftest,
        "tests/test_shop.py": REAL,
    }
    _commit(repo, files)
    code, report = _prove(repo, "--base", "HEAD^")
    assert (code, report["verdict"]) == (2, "inconclusive")
    assert "shop.py" in report["reason"]


@pytest.mark.parametrize(
    ("files", "why"),
    [
        ({"shop.py": NEW}, "no changed test"),
        ({"tests/test_shop.py": BLIND, "NOTES.md": "x\n"}, "only tests and docs"),
    ],
)
def test_a_change_with_nothing_to_prove_is_inconclusive(
    repo: Path, files: dict[str, str], why: str
) -> None:
    _commit(repo, files)
    code, report = _prove(repo, "--base", "HEAD^")
    assert code == 2
    assert why in report["reason"]


def test_a_test_that_guards_a_document_counts(repo: Path) -> None:
    text = (
        "from pathlib import Path\n\ndef test_notes():\n"
        '    assert "limit" in Path("NOTES.md").read_text()\n'
    )
    _commit(repo, {"NOTES.md": "none\n"})
    _commit(repo, {"NOTES.md": "limit\n", "tests/test_notes.py": text})
    assert _prove(repo, "--base", "HEAD^")[0] == 0


def test_a_runner_that_never_starts_is_inconclusive(repo: Path) -> None:
    _commit(repo, {"shop.py": NEW, "tests/test_shop.py": REAL})
    for runner in ("no-such-runner", f"{sys.executable} -c pass"):
        code, report = _prove(repo, "--base", "HEAD^", "--runner", runner)
        assert (code, report["verdict"]) == (2, "inconclusive"), report


def test_an_unknown_base_is_inconclusive(repo: Path) -> None:
    code, report = _prove(repo, "--base", "no-such-ref")
    assert code == 2
    assert "no-such-ref" in report["reason"]


def test_a_declared_reason_is_carried_and_passes(repo: Path) -> None:
    _commit(repo, {"shop.py": NEW, "tests/test_shop.py": BLIND})
    code, report = _prove(repo, "--base", "HEAD^", "--declared", "pins old behavior")
    assert (code, report["verdict"]) == (0, "never-red")
    assert report["declared"] == "pins old behavior"


def test_it_ignores_the_git_variables_of_a_hook(repo: Path, tmp_path: Path) -> None:
    _commit(repo, {"shop.py": NEW, "tests/test_shop.py": REAL})
    index = str(tmp_path / "other-index")
    code, _ = _prove(repo, "--base", "HEAD^", GIT_INDEX_FILE=index, GIT_DIR="/nope")
    assert code == 0


#: Stands in for `uv run pytest`: a launcher whose child does the work. The
#: child writes its process id, then waits far longer than any test here.
_LAUNCHER = """\
import subprocess, sys
child = "import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(60)"
subprocess.run([sys.executable, "-c", child, {pidfile!r}])
"""


def _wait_until(ready: Callable[[], bool]) -> bool:
    for _ in range(100):
        if ready():
            return True
        time.sleep(0.05)
    return False


def _gone(pid: int) -> bool:
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except (FileNotFoundError, ProcessLookupError):
        return True
    return state == "Z"


@pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="reads /proc")
@pytest.mark.parametrize("how", ["timeout", "terminated"])
def test_a_stopped_run_leaves_nothing_behind(
    repo: Path, tmp_path: Path, how: str
) -> None:
    """`uv run pytest` is two processes, and killing uv left pytest running."""
    _commit(repo, {"shop.py": NEW, "tests/test_shop.py": REAL})
    pidfile, launcher, temp = (tmp_path / n for n in ("pid", "launch.py", "temp"))
    temp.mkdir()
    launcher.write_text(_LAUNCHER.format(pidfile=str(pidfile)))
    limit = "2" if how == "timeout" else "50"
    run = subprocess.Popen(
        [sys.executable, str(SCRIPT), "--base", "HEAD^", "--timeout", limit]
        + ["--runner", f"{sys.executable} {launcher}"],
        cwd=repo,
        env={**os.environ, "TMPDIR": str(temp)},
        stdout=subprocess.PIPE,
        text=True,
    )
    assert _wait_until(lambda: pidfile.is_file() and pidfile.read_text() != "")
    if how == "terminated":
        run.terminate()
    out, _ = run.communicate(timeout=20)
    child = int(pidfile.read_text())
    try:
        assert _wait_until(lambda: _gone(child)), "the test run is still going"
    finally:
        if not _gone(child):
            os.kill(child, signal.SIGKILL)
    assert run.returncode == (2 if how == "timeout" else 143)
    assert ("did not finish" in out) == (how == "timeout")
    assert list(temp.iterdir()) == []
    assert len(_git(repo, "worktree", "list").splitlines()) == 1
