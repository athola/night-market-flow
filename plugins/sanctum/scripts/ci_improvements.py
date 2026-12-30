#!/usr/bin/env python3
"""Find what a project's CI could do better, and which tools it does not use yet.

The default scan reads tracked files and nothing else. Three flags add a
network source each: --history (past runs), --discover (tools the catalog
lacks) and --verify (that every catalog entry exists in its registry).

The scan is advisory. It exits 0 with findings, 2 on a usage error, and it
never installs or edits anything. A suggestion a project has turned down goes
in `.github/ci-improvements.json` with the reason, and is not made again:

    {"declined": {"cargo-nextest": "we need doctests", "no-timeout:ci.yml": "..."}}
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess  # nosec B404 - runs git with a fixed argument list
import sys
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass, field
from fnmatch import fnmatch
from functools import cached_property, partial
from pathlib import Path
from typing import Any

import ci_tool_sources as sources
from ci_shell import is_condition, pipelines, words

try:
    import yaml
except ImportError:
    sys.exit(
        "ci_improvements needs PyYAML: "
        "uv tool run --with pyyaml python ci_improvements.py"
    )

CATALOG = Path(__file__).with_name("ci_tool_catalog.json")
DECLINED = ".github/ci-improvements.json"
HOOKS = ".pre-commit-config.yaml"
MAX_BYTES = 1_000_000

#: The tracked file that shows an ecosystem is in use.
ECOSYSTEMS: dict[str, tuple[str, ...]] = {
    "rust": ("Cargo.toml",),
    "python": ("pyproject.toml", "setup.py", "requirements*.txt"),
    "node": ("package.json",),
    "shell": ("*.sh",),
    "actions": (".github/workflows/*.y*ml",),
    "any": ("*",),
}
#: Files that belong to a generated or sample project, not to this one.
SAMPLE_DIRS = {"templates", "fixtures", "testdata", "vendor", "node_modules"}
#: Where a tool shows up when people run it by hand.
LOCAL_FILES = (
    "Makefile",
    "*.mk",
    "justfile",
    "tox.ini",
    "noxfile.py",
    "pyproject.toml",
    "Cargo.toml",
    "package.json",
    HOOKS,
)

WHY = {
    "no-workflows": "nothing checks a change before it merges",
    "unreadable": "the file is not valid YAML, and the rest of it went unread",
    "no-timeout": "a hung job runs for 6 hours before GitHub stops it",
    "no-concurrency": "each push to a pull request leaves the older run going",
    "floating-install": "a new release can break or compromise the run",
    "no-cache": "every run downloads or compiles the dependencies again",
    "pipe-hides-failure": "the step passes when the command before the pipe fails",
    "hooks-not-in-ci": "a commit made without the hooks is never checked",
}


@dataclass(frozen=True)
class Finding:
    """One weakness in one workflow."""

    kind: str
    workflow: str
    detail: str


@dataclass
class Suggestion:
    """A tool that would close a gap the project has."""

    name: str
    ecosystem: str
    group: str
    closes: str
    run: str
    alternatives: list[str] = field(default_factory=list)


@dataclass
class Gaps:
    """What the catalog says about one project."""

    missing: list[Suggestion]
    local_only: list[str]


def _matches(path: str, pattern: str) -> bool:
    return fnmatch(path, pattern) or fnmatch(path, f"*/{pattern}")


class Project:
    """The tracked files of a repository, read once."""

    def __init__(self, root: Path) -> None:
        """List the files git tracks under root, without sample projects."""
        listed = subprocess.run(  # noqa: S603 - fixed program  # nosec B603 B607
            ["git", "-C", str(root), "ls-files", "-z"],  # noqa: S607 - git from PATH
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.root = root
        self.files = [
            path
            for path in listed.split("\0")
            if path and not SAMPLE_DIRS & set(path.split("/")[:-1])
        ]

    def matching(self, *patterns: str) -> list[str]:
        """Return tracked paths that match any pattern, at any depth."""
        return [f for f in self.files if any(_matches(f, p) for p in patterns)]

    def read(self, path: str) -> str:
        """Return a tracked file's text, or nothing if deleted or very large."""
        full = self.root / path
        if not full.is_file() or full.stat().st_size > MAX_BYTES:
            return ""
        return full.read_text(encoding="utf-8", errors="replace")

    @cached_property
    def workflows(self) -> dict[str, dict[Any, Any] | None]:
        """Each root workflow parsed, or None when it cannot be."""
        parsed: dict[str, dict[Any, Any] | None] = {}
        for path in self.files:
            if not fnmatch(path, ".github/workflows/*.y*ml"):
                continue
            try:
                data = yaml.safe_load(self.read(path))
            except yaml.YAMLError:
                data = None
            parsed[Path(path).name] = data if isinstance(data, dict) else None
        return parsed

    @cached_property
    def ci_text(self) -> str:
        """The commands and actions CI runs, without names or comments."""
        parts: list[str] = []
        for flow in self.workflows.values():
            for _, job in _jobs(flow):
                parts.append(str(job.get("uses", "")))
                for step in _steps(job):
                    parts += [str(step.get("uses", "")), str(step.get("with", ""))]
                    parts.append(_uncommented(str(step.get("run", ""))))
        text = "\n".join(parts)
        if _RUNS_HOOKS.search(text):
            text += "\n" + _uncommented(self.read(HOOKS))
        return text

    @cached_property
    def local_text(self) -> str:
        """The files in which a tool is configured or run by hand."""
        return "\n".join(
            _uncommented(self.read(f)) for f in self.matching(*LOCAL_FILES)
        )

    @cached_property
    def ecosystems(self) -> set[str]:
        """The ecosystems this project's own files belong to."""
        return {eco for eco, marks in ECOSYSTEMS.items() if self.matching(*marks)}


# -- the pipeline as it stands ------------------------------------------------

_RUNS_HOOKS = re.compile(r"\bpre-commit(?:/action|\s+run)|\bprek\s+run|\bprek-action")
_COMPILES = re.compile(r"\bcargo\s+(?:build|test|check|clippy|nextest|llvm-cov|bench)")
_RUST_CACHE = re.compile(r"rust-cache|actions/cache|sccache")
_PIP_SET = re.compile(r"(?<!uv )\bpip3? install\b[^\n]*(?:\s-r|\s-e|\s\.)")
_NODE_SET = re.compile(r"\b(?:npm (?:ci|install|i)|pnpm (?:install|i)|yarn)\b(?! -g)")
_PRINTERS = {"echo", "printf", "cat", "ls", "sort", "head", "tail", "jq", "date"}
_FILTERS = {"tee", "tail", "head", "sed", "awk", "sort", "cat"}
_TAKES_VALUE = {
    *("-r", "-c", "-e", "--requirement", "--constraint", "--editable", "--features"),
    *("--index-url", "--extra-index-url", "--python", "--target", "--with", "--root"),
}


def _uncommented(text: str) -> str:
    return re.sub(r"(?m)^\s*#.*$", "", text)


def _jobs(flow: dict[Any, Any] | None) -> Iterator[tuple[str, dict[str, Any]]]:
    jobs = (flow or {}).get("jobs")
    for name, job in (jobs if isinstance(jobs, dict) else {}).items():
        if isinstance(job, dict):
            yield str(name), job


def _steps(job: dict[str, Any]) -> list[dict[str, Any]]:
    return [s for s in job.get("steps") or [] if isinstance(s, dict)]


def _triggers(flow: dict[Any, Any]) -> set[str]:
    on = flow.get("on", flow.get(True))  # YAML 1.1 reads a bare `on` as true
    return {on} if isinstance(on, str) else set(on or ())


def _packages(args: list[str]) -> list[str]:
    """Return the package words of an install command, without option values."""
    named, skip = [], False
    for arg in args:
        if skip or arg.startswith("-"):
            skip = not skip and arg in _TAKES_VALUE
        else:
            named.append(arg)
    return named


def _floating(command: str) -> list[str]:
    """Return the packages one command installs at whatever version is newest."""
    parts = words(command)
    if parts[:1] and re.fullmatch(r"python[\d.]*", parts[0]) and "-m" in parts[:2]:
        parts = parts[2:]
    if parts[:1] == ["uv"] and parts[1:2] == ["pip"]:
        parts = parts[1:]
    head = " ".join(parts[:3])
    if re.match(r"(?:pip3?|pipx) install\b", head):
        named, pin = _packages(parts[2:]), "=="
    elif head == "uv tool install":
        named, pin = _packages(parts[3:]), "=="
    elif re.match(r"cargo b?install\b", head):
        if re.search(r"\s--(?:version|vers|path|git)\b", command):
            return []
        named, pin = _packages(parts[2:]), "@"
    elif re.match(r"npm (?:install|i)\b", head) and {"-g", "--global"} & set(parts):
        named, pin = _packages(parts[2:]), "@"
    else:
        return []
    return [
        name
        for name in named
        if pin not in name[1:]
        and not re.search(r"^\.|\$|\.whl$|://|^/|\s@\s", name)
        and name != "pip"
    ]


def _hidden_failures(script: str) -> list[str]:
    """Return commands whose failure a pipe to a filter throws away."""
    if "pipefail" in script or "PIPESTATUS" in script:
        return []
    return [
        stages[0].split("\n")[0]
        for stages in pipelines(script)
        if len(stages) > 1
        and not is_condition(stages[0])
        and words(stages[0])[:1]
        and words(stages[0])[0] not in _PRINTERS
        and words(stages[-1])[:1]
        and words(stages[-1])[0] in _FILTERS
    ]


def _shell(flow: dict[Any, Any], job: dict[str, Any], step: dict[str, Any]) -> str:
    for level in (job, flow):
        default = ((level.get("defaults") or {}).get("run") or {}).get("shell")
        if default and "shell" not in step:
            return str(default)
    return str(step.get("shell", ""))


def _uncached(job: dict[str, Any]) -> str:
    """Name the dependency set a job fetches without a cache, if it does."""
    steps = _steps(job)
    text = "\n".join(_uncommented(str(s.get("run", ""))) for s in steps)
    uses = " ".join(str(s.get("uses", "")) for s in steps)
    if _COMPILES.search(text) and not _RUST_CACHE.search(uses + text):
        return "cargo"
    for action, install, label in (
        ("actions/setup-python", _PIP_SET, "pip"),
        ("actions/setup-node", _NODE_SET, "npm"),
    ):
        setups = [s for s in steps if str(s.get("uses", "")).startswith(action)]
        cached = any("cache" in (s.get("with") or {}) for s in setups)
        if setups and install.search(text) and not cached:
            return "" if "actions/cache" in uses else label
    return ""


def _floating_in(step: dict[str, Any]) -> list[str]:
    """Return what one step installs at whatever version is newest."""
    script = str(step.get("run", ""))
    named = [n for stages in pipelines(script) for s in stages for n in _floating(s)]
    action = str(step.get("uses", "")).split("@", maxsplit=1)[0]
    options = (step.get("with") or {}).items()
    return named + [action for k, v in options if "version" in str(k) and v == "latest"]


def _workflow_findings(name: str, flow: dict[Any, Any]) -> Iterator[Finding]:
    jobs = list(_jobs(flow))
    # A reusable workflow sets its own limits.
    own = [(n, job) for n, job in jobs if "uses" not in job]
    steps = [(job, step) for _, job in own for step in _steps(job)]
    on_pull = {"pull_request", "pull_request_target"} & _triggers(flow)
    unlimited = on_pull and "concurrency" not in flow
    places = {
        "no-timeout": [n for n, job in own if "timeout-minutes" not in job],
        "no-cache": [f"{n} ({_uncached(job)})" for n, job in own if _uncached(job)],
        "floating-install": [n for _, step in steps for n in _floating_in(step)],
        "pipe-hides-failure": [
            command
            for job, step in steps
            if not _shell(flow, job, step)
            for command in _hidden_failures(str(step.get("run", "")))
        ],
        "no-concurrency": [n for n, j in jobs if unlimited and "concurrency" not in j],
    }
    for kind, where in places.items():
        if where:
            yield Finding(kind, name, ", ".join(dict.fromkeys(where)))


def pipeline_findings(project: Project) -> list[Finding]:
    """Judge every workflow, and what no workflow does."""
    if not project.workflows:
        return [Finding("no-workflows", ".github/workflows", "no workflow is tracked")]
    found = []
    for name, flow in project.workflows.items():
        if flow is None:
            found.append(Finding("unreadable", name, "cannot be parsed"))
        else:
            found += _workflow_findings(name, flow)
    hooks = project.read(HOOKS) if HOOKS in project.files else ""
    if hooks and not _RUNS_HOOKS.search(project.ci_text):
        detail = "no workflow runs pre-commit"
        if re.search(r"(?m)^ci:", hooks):
            detail += " (it has a `ci:` section: check that pre-commit.ci is installed)"
        found.append(Finding("hooks-not-in-ci", HOOKS, detail))
    return found


# -- tools the project does not use -------------------------------------------


def load_catalog() -> list[dict[str, Any]]:
    """Return the tools this scan can suggest."""
    tools: list[dict[str, Any]] = json.loads(CATALOG.read_text(encoding="utf-8"))[
        "tools"
    ]
    return tools


def _helps(tool: dict[str, Any], project: Project) -> bool:
    """Tell whether the project has what the tool works on."""
    needs = tool.get("needs", {})
    if "files" in needs and not project.matching(*needs["files"]):
        return False
    return all(
        any(re.search(pattern, project.read(f)) for f in project.matching(glob))
        for glob, pattern in needs.get("text", {}).items()
    )


def tool_gaps(project: Project, declined: dict[str, str] | None = None) -> Gaps:
    """Compare the catalog with what the project runs, one tool per job."""
    active = [t for t in load_catalog() if t["ecosystem"] in project.ecosystems]
    # A tool for any language stands down where a specific one does the same job.
    specific = {t["group"] for t in active if t["ecosystem"] != "any"}
    covered: set[tuple[str, str]] = set()
    local_only = []
    for tool in active:
        in_ci = re.search(tool["detect"], project.ci_text)
        at_hand = re.search(tool["detect"], project.local_text)
        if in_ci or at_hand:
            covered.add((tool["ecosystem"], tool["group"]))
            if not in_ci and not tool.get("library"):
                local_only.append(tool["name"])
    missing: dict[tuple[str, str], Suggestion] = {}
    spare = []
    for tool in active:
        eco, group = tool["ecosystem"], tool["group"]
        if (
            {(eco, group), ("any", group)} & covered
            or {tool["name"], group} & set(declined or {})
            or not _helps(tool, project)
        ):
            continue
        if (eco, group) in missing:
            missing[eco, group].alternatives.append(tool["name"])
        elif eco == "any" and group in specific:
            spare.append(tool)
        else:
            shown = {k: tool[k] for k in ("name", "ecosystem", "group", "closes")}
            missing[eco, group] = Suggestion(run=tool["run"], **shown)
    for tool in spare:
        for suggestion in missing.values():
            if suggestion.group == tool["group"]:
                suggestion.alternatives.append(tool["name"])
    return Gaps(list(missing.values()), local_only)


# -- the report ---------------------------------------------------------------


def read_declined(root: Path) -> dict[str, str]:
    """Return the suggestions this project turned down, with the reasons."""
    path = root / DECLINED
    if not path.is_file():
        return {}
    declined = json.loads(path.read_text(encoding="utf-8"))["declined"]
    return {str(name): str(reason) for name, reason in declined.items()}


def build_report(
    root: Path, *, history: bool = False, discover: bool = False, verify: bool = False
) -> dict[str, Any]:
    """Return every finding as plain data."""
    project = Project(root)
    declined = read_declined(root)

    def wanted(kind: str, workflow: str) -> bool:
        return not {kind, f"{kind}:{workflow}"} & set(declined)

    report: dict[str, Any] = {
        "ecosystems": sorted(project.ecosystems - {"any"}),
        "pipeline": [
            asdict(f) for f in pipeline_findings(project) if wanted(f.kind, f.workflow)
        ],
        "tools": asdict(tool_gaps(project, declined)),
        "declined": declined,
        "not_checked": [],
    }

    def ask(name: str, question: Callable[[], Any]) -> None:
        try:
            report[name] = question()
        except (sources.Unavailable, sources.NotFound, OSError) as error:
            report["not_checked"].append(f"{name}: {error}")

    if history:
        ask(
            "history",
            lambda: [
                f for f in sources.history(root) if wanted(f["kind"], f["workflow"])
            ],
        )
    if discover:
        known = {t["name"] for t in load_catalog()} | set(declined)
        if "rust" in project.ecosystems:
            ask("new_crates", lambda: sources.discover_crates(known))
        ask_github = partial(sources.gh_json, root)
        for eco, language in (("python", "python"), ("node", "typescript")):
            if eco in project.ecosystems:
                search = partial(
                    sources.discover_repositories, language, known, ask_github
                )
                ask(f"new_{eco}_tools", search)
    if verify:
        ask("catalog", lambda: sources.verify(load_catalog()))
    return report


def _table(header: tuple[str, ...], rows: list[tuple[str, ...]]) -> list[str]:
    lines = [header, tuple("---" for _ in header), *rows]
    return [
        "| " + " | ".join(c.replace("|", "\\|") for c in row) + " |" for row in lines
    ]


def render(report: dict[str, Any]) -> str:
    """Return the report as Markdown, for a terminal or a job summary."""
    out = ["## Pipeline", ""]
    rows: list[tuple[str, ...]] = [
        (f["workflow"], f["kind"], f["detail"], WHY[f["kind"]])
        for f in report["pipeline"]
    ]
    out += _table(("Where", "Finding", "Detail", "Why it matters"), rows)
    if not rows:
        out = ["## Pipeline", "", "No weakness found."]
    if "history" in report:
        out += ["", "## Run history", ""]
        rows = [(f["workflow"], f["kind"], f["detail"]) for f in report["history"]]
        out += (
            _table(("Workflow", "Finding", "Detail"), rows)
            if rows
            else ["Every workflow runs well."]
        )
    out += ["", "## Tools that would close a gap", ""]
    rows = [
        (t["name"], t["closes"], f"`{t['run']}`", ", ".join(t["alternatives"]))
        for t in report["tools"]["missing"]
    ]
    header = ("Tool", "What it finds", "Command", "Alternatives")
    out += _table(header, rows) if rows else ["None."]
    if report["tools"]["local_only"]:
        names = ", ".join(report["tools"]["local_only"])
        out += [
            "",
            f"Set up in the project, but not named in a workflow step: {names}. "
            "A make target or script that CI calls may still run them.",
        ]
    for key, title in (
        ("new_crates", "Crates the catalog does not know"),
        ("new_python_tools", "Newer Python tools on GitHub (stars are a weak signal)"),
        (
            "new_node_tools",
            "Newer TypeScript tools on GitHub (stars are a weak signal)",
        ),
    ):
        if key in report:
            unit = "Recent downloads" if key == "new_crates" else "Stars"
            rows = [(c["name"], f"{c['uses']:,}") for c in report[key][:15]]
            out += ["", f"## {title}", ""]
            out += _table(("Name", unit), rows) if rows else ["None."]
    if "catalog" in report:
        bad = [n for n, v in report["catalog"].items() if v in ("missing", "unknown")]
        good = len(report["catalog"]) - len(bad)
        out += ["", "## Catalog", "", f"{good} tools found in their registry."]
        out += [f"- {n}: {report['catalog'][n]}" for n in bad]
    if report["declined"]:
        out += ["", "## Declined earlier", ""]
        out += [f"- {name}: {reason}" for name, reason in report["declined"].items()]
    if report["not_checked"]:
        out += ["", "## Not checked", ""]
        out += [f"- {reason}" for reason in report["not_checked"]]
    return "\n".join(out)


def warning_lines(report: dict[str, Any]) -> list[str]:
    """Return GitHub warning lines, which show on the run's own page."""
    found = report.get("history", []) + report["pipeline"]
    lines = [f"{f['workflow']}: {f['kind']}: {f['detail']}" for f in found]
    lines += [
        f"{name} is in the tool catalog but not in its registry"
        for name, version in report.get("catalog", {}).items()
        if version == "missing"
    ]
    return [f"::warning title=CI improvement::{line}" for line in lines]


def main(argv: list[str] | None = None) -> int:
    """Run the scan and print it."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("root", nargs="?", default=".", type=Path)
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    parser.add_argument("--history", action="store_true", help="judge past runs (gh)")
    parser.add_argument("--discover", action="store_true", help="look for new tools")
    parser.add_argument("--verify", action="store_true", help="check the catalog")
    parser.add_argument(
        "--annotate", action="store_true", help="also write GitHub warnings to stderr"
    )
    args = parser.parse_args(argv)
    try:
        report = build_report(
            args.root,
            history=args.history,
            discover=args.discover,
            verify=args.verify,
        )
    except subprocess.CalledProcessError:
        parser.error(f"{args.root} is not a git repository")
    except (json.JSONDecodeError, KeyError, AttributeError) as error:
        parser.error(f'{DECLINED} must be {{"declined": {{name: reason}}}} ({error})')
    print(json.dumps(report, indent=2) if args.format == "json" else render(report))
    if args.annotate:
        print("\n".join(warning_lines(report)), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
