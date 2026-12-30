"""Every plugin script a shipped doc tells a session to run, runs where it is read.

A skill is read in the user's project. ``scripts/x.py`` is the project's own
folder there, and ``plugins/<name>/`` exists only in a checkout of this
repository. ``${CLAUDE_PLUGIN_ROOT}`` is the one path that holds in both.

A script that needs PyYAML names it, because a plain ``python3`` may not
have it: ``uv tool run --with pyyaml python``. ``uv run``
would build the user's project first and start its python.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
PLUGINS = REPO_ROOT / "plugins"
SHIPPED = {"skills", "commands", "agents", "workflows", "shared-modules"}

GAP = r"(?:[ \t]|\\?\n)+"
OPTION = rf"--[\w-]+{GAP}(?:\"[^\"\n]+\"{GAP}|(?!-|python)\S+{GAP})?"
INTERPRETER = rf"(?:uv (?:tool )?run{GAP}(?:{OPTION})*)?\b(?:python3?|bash)"
COMMAND = re.compile(
    rf"({INTERPRETER}){GAP}(?!-)"
    r"(\"?(?:\$\{\w+\}/)?(?:[\w.-]+/)*scripts/[\w/.-]+\.(?:py|sh)\"?)"
)
SIBLING = re.compile(
    r"sibling_plugins\.py\"(?: \\)?\s+([a-z-]+)\s+(?:\\\s+)?(scripts/[\w/.-]+\.py)"
)
ROOT = "${CLAUDE_PLUGIN_ROOT}/"

# Read by a person in a terminal, or copied into a CI file, where the
# variable is not set. Each says which folder it runs from.
NOT_FOR_A_SESSION = re.compile(r"/README\.md$")
# Lines that show a file the user's own project holds, or quote the repo.
THEIRS = {
    "plugins/abstract/commands/make-dogfood.md",
    "plugins/attune/skills/precommit-setup/modules/ci-integration.md",
    "plugins/attune/skills/precommit-setup/modules/validation-hooks.md",
    "plugins/pensive/skills/unified-review-playbook/modules/"
    "makefile-plugin-dogfood-checks.md",
}


def _docs() -> list[tuple[str, str, str]]:
    found = []
    # One glob per folder: a wider one walks every plugin's .venv.
    for path in sorted(p for kind in SHIPPED for p in PLUGINS.glob(f"*/{kind}/**/*")):
        plugin = path.relative_to(PLUGINS).parts[0]
        rel = path.relative_to(REPO_ROOT).as_posix()
        if path.suffix not in {".md", ".js"}:
            continue
        if "/node_modules/" in rel or NOT_FOR_A_SESSION.search(rel):
            continue
        found.append((plugin, rel, path.read_text(encoding="utf-8")))
    return found


DOCS = _docs()


def _owned(plugin: str, script: str) -> bool:
    bare = script.strip('"')
    if bare.startswith("plugins/"):
        return True
    return any((base / bare).is_file() for base in (PLUGINS / plugin, REPO_ROOT))


def _says_checkout_only(text: str, match: re.Match[str]) -> bool:
    """No plugin ships this repository's own scripts, so the doc says where they are."""
    near = text[max(0, match.start() - 500) : match.end() + 500]
    return "night-market checkout" in " ".join(near.split())


def _line(text: str, match: re.Match[str]) -> int:
    return text[: match.start()].count("\n") + 1


def _misplaced() -> list[str]:
    return [
        f"{rel}:{_line(text, match)}: {match[2]}"
        for plugin, rel, text in DOCS
        for match in COMMAND.finditer(text)
        if not match[2].startswith(f'"{ROOT}')
        and not match[2].startswith("${CLAUDE_SKILL_DIR}/")
        and not (_owned(plugin, match[2]) and _says_checkout_only(text, match))
        and (_owned(plugin, match[2]) if rel in THEIRS else True)
    ]


def test_every_script_command_starts_from_the_plugin_folder() -> None:
    assert _misplaced() == []


def test_no_quoted_path_breaks_the_string_around_it() -> None:
    """``Bash("python3 "${CLAUDE_PLUGIN_ROOT}/x.py"")`` ends at the second quote."""
    assert [
        f"{rel}:{number}"
        for _, rel, text in DOCS
        for number, line in enumerate(text.splitlines(), 1)
        if line.split(f'"{ROOT}')[0].count('"') % 2 and f'"{ROOT}' in line
        if "'" not in line.split(f'"{ROOT}')[0]
    ] == []


NAMES = "|".join(sorted(p.name for p in PLUGINS.iterdir() if p.is_dir()))
# The same mistake without an interpreter in front of the script.
IN_THE_REPO = re.compile(
    rf"(?:\b(?:cd|source|bash)\s+|--(?:project|directory)[ =]|PYTHONPATH=|"
    rf"sys\.path\.insert\([^)\n]*)[\"']?plugins/(?:{NAMES})\b"
    rf"|^[ \t]*plugins/(?:{NAMES})/\S+\.(?:py|sh)\b",
    re.MULTILINE,
)


def test_no_command_enters_a_plugin_folder_of_this_repository() -> None:
    assert [
        f"{rel}:{_line(text, match)}: {match[0].strip()}"
        for _, rel, text in DOCS
        for match in IN_THE_REPO.finditer(text)
        if not _says_checkout_only(text, match)
    ] == []


FENCE = re.compile(r"^[ \t]*```(?:bash|sh|shell)\n(.*?)^[ \t]*```", re.M | re.S)
MODULE = re.compile(r"\bpython3? -m ((?!scripts\b)\w+)((?:\.\w+)*)")
SRC = 'PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/src"'


def _modules() -> dict[tuple[Path, str], str]:
    """Each plugin module a fenced command runs, with the fence it is in."""
    return {
        (PLUGINS / plugin / "src", match[1] + match[2]): fence[1]
        for plugin, _, text in DOCS
        for fence in FENCE.finditer(text)
        for match in MODULE.finditer(fence[1])
        if (PLUGINS / plugin / "src" / match[1]).is_dir()
    }


def test_every_module_command_names_where_the_package_is(tmp_path: Path) -> None:
    """Nothing installs a plugin's package into the project a session is in."""
    modules = _modules()
    assert len(modules) > 10, "the sweep found too few modules to mean anything"
    assert [name for (_, name), fence in modules.items() if SRC not in fence] == []

    def check(item: tuple[tuple[Path, str], str]) -> str:
        (src, name), fence = item
        if "--with" in fence:
            return ""
        why = _run(["-m", name], tmp_path, src)
        return why and f"{name}: {why}"

    with ThreadPoolExecutor(4) as pool:
        assert [c for c in pool.map(check, modules.items()) if c] == []


def _scripts() -> dict[Path, set[str]]:
    """Each script a doc runs, with the interpreters it is run under."""
    found = defaultdict(set)
    for plugin, _, text in DOCS:
        for match in COMMAND.finditer(text):
            script = match[2].strip('"')
            if not script.startswith(ROOT) or not script.endswith(".py"):
                continue
            sibling = SIBLING.match(text, match.end() - len('sibling_plugins.py"'))
            target = (
                PLUGINS / sibling[1] / sibling[2]
                if sibling
                else PLUGINS / plugin / script[len(ROOT) :]
            )
            found[target].add(match[1])
    return found


SCRIPTS = _scripts()


def _run(target: list[str], cwd: Path, extra_path: Path | None) -> str:
    """Start *target* with no site-packages but the ones given; return a complaint."""
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    if extra_path:
        env["PYTHONPATH"] = str(extra_path)
    done = subprocess.run(
        [sys.executable, "-S", *target, "--help"],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=60,
        check=False,
    )
    if done.returncode == 0 and "usage" in done.stdout.lower():
        return ""
    return (done.stderr or done.stdout).strip()[-300:] or f"exit {done.returncode}"


def test_every_documented_script_starts_from_an_unrelated_folder(
    tmp_path: Path,
) -> None:
    """``-S`` hides every installed package, so what a script needs shows."""
    assert len(SCRIPTS) > 50, "the sweep found too few commands to mean anything"
    only_yaml = tmp_path / "site"
    only_yaml.mkdir()
    (only_yaml / "yaml").symlink_to(Path(yaml.__file__).parent)
    cwd = tmp_path / "project"
    cwd.mkdir()

    def check(item: tuple[Path, set[str]]) -> list[str]:
        script, interpreters = item
        if not script.is_file():
            return [f"{script} does not exist"]
        # ``--with-editable`` brings the plugin's own dependencies, yaml included.
        named = {"pyyaml" in i or "--with-editable" in i for i in interpreters}
        return [
            f"{script.relative_to(PLUGINS)} (yaml={has_yaml}): {why}"
            for has_yaml in named
            if (why := _run([str(script)], cwd, only_yaml if has_yaml else None))
        ]

    with ThreadPoolExecutor(4) as pool:
        complaints = [c for found in pool.map(check, SCRIPTS.items()) for c in found]
    assert complaints == []


@pytest.mark.parametrize("name", ["imbue", "abstract"])
def test_the_sibling_runner_reaches_a_plugin_in_both_layouts(
    name: str, tmp_path: Path
) -> None:
    """A checkout keeps plugins side by side, an install adds a version folder."""
    runner = (PLUGINS / "leyline/src/leyline/sibling_plugins.py").read_text("utf-8")
    for layout in ("{}", "{}/2.0.0"):
        base = tmp_path / layout.count("/").__str__()
        mine, other = base / layout.format("pensive"), base / layout.format(name)
        for root in (mine, other):
            (root / ".claude-plugin").mkdir(parents=True)
            (root / "scripts").mkdir()
        (mine / "scripts/run.py").write_text(runner, "utf-8")
        (other / "scripts/x.py").write_text(
            "import sys; print(sys.argv[1:]); sys.exit(7)", "utf-8"
        )
        done = subprocess.run(
            [sys.executable, mine / "scripts/run.py", name, "scripts/x.py", "--a", "b"],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=False,
        )
        assert (done.returncode, done.stdout.strip()) == (7, "['--a', 'b']")


@pytest.mark.parametrize(
    ("plugin", "script", "says"),
    [
        ("absent", "scripts/x.py", "absent is not installed"),
        ("other", "scripts/gone.py", "has no scripts/gone.py"),
        ("other", "../../etc/x.py", "has no ../../etc/x.py"),
    ],
)
def test_the_sibling_runner_names_what_is_missing(
    plugin: str, script: str, says: str, tmp_path: Path
) -> None:
    for name in ("mine", "other"):
        (tmp_path / name / ".claude-plugin").mkdir(parents=True)
    (tmp_path / "etc").mkdir()
    (tmp_path / "etc/x.py").write_text("print('ran')", "utf-8")
    runner = tmp_path / "mine/run.py"
    runner.write_text(
        (PLUGINS / "leyline/src/leyline/sibling_plugins.py").read_text("utf-8"), "utf-8"
    )
    done = subprocess.run(
        [sys.executable, runner, plugin, script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 3
    assert says in done.stderr
    assert done.stdout == ""
