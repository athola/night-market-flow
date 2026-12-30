"""Makefile parsing and target analysis for the dogfooder package."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import yaml


def load_target_catalog() -> dict[str, Any]:
    """Load the Makefile target catalog from YAML data.

    Returns:
        Dictionary containing essential_targets, recommended_targets,
        convenience_targets, and skip_dirs lists.

    """
    # When imported as a package, __file__ is dogfooder/parser.py,
    # so we go up two levels to reach the plugin root, then into data/.
    script_dir = Path(__file__).parent.parent
    catalog_path = script_dir.parent / "data" / "makefile_target_catalog.yaml"

    with catalog_path.open(encoding="utf-8") as f:
        catalog = yaml.safe_load(f)
        return cast("dict[str, Any]", catalog)


class DocumentationCommandExtractor:
    """Extract documented commands from READMEs and documentation."""

    # Pattern for slash commands in documentation
    # A command may carry its plugin's namespace (`/plugin:cmd`). The
    # namespace is captured on its own so the command name is the part
    # after the colon, and the caller can tell one plugin's command from
    # another's.
    _SLASH = r"/(?:(?P<ns>[\w-]+):)?(?P<cmd>[\w-]+)"
    COMMAND_PATTERNS = [
        rf"`{_SLASH}(?:\s+(?P<args>[^\n`]+))?`",  # `/-command args`
        rf"```bash\s*{_SLASH}(?P<args>[^\n]*)",  # Code blocks with /-commands
        rf"^\s*{_SLASH}",  # Lines starting with /-command
        rf"\[\\\?`{_SLASH}",  # Escaped commands
    ]

    # Pattern for CLI tool invocations
    CLI_PATTERNS = [
        r"`claude\s+([^\n`]+)`",  # `claude command args`
        r"```bash\s+claude\s+([^\n]+)",  # Code blocks
    ]

    def __init__(self, root_dir: Path):
        self.root_dir = root_dir

    def extract_from_file(self, filepath: Path) -> list[dict[str, Any]]:
        """Extract commands from a single file."""
        commands = []
        seen: set[tuple[str, int, str]] = set()  # (command/invocation, line, type)
        content = filepath.read_text()

        # Extract slash commands
        for pattern in self.COMMAND_PATTERNS:
            for match in re.finditer(pattern, content, re.MULTILINE):
                cmd = match.group("cmd")
                args = match.groupdict().get("args") or ""
                line_num = content[: match.start()].count("\n") + 1
                cmd_key = (cmd, line_num, "slash-command")

                if cmd_key not in seen:
                    seen.add(cmd_key)
                    commands.append(
                        {
                            "type": "slash-command",
                            "command": cmd,
                            "namespace": match.group("ns"),
                            "args": args.strip() if args else "",
                            "source": str(filepath.relative_to(self.root_dir)),
                            "line": line_num,
                        }
                    )

        # Extract CLI invocations
        for pattern in self.CLI_PATTERNS:
            for match in re.finditer(pattern, content, re.MULTILINE):
                invocation = match.group(1)
                line_num = content[: match.start()].count("\n") + 1
                inv_key = (invocation.strip(), line_num, "cli-invocation")

                if inv_key not in seen:
                    seen.add(inv_key)
                    commands.append(
                        {
                            "type": "cli-invocation",
                            "invocation": invocation.strip(),
                            "source": str(filepath.relative_to(self.root_dir)),
                            "line": line_num,
                        }
                    )

        return commands


_SCRIPT_PATH = re.compile(
    r"(?:\$\{CLAUDE_PLUGIN_ROOT\}|plugins/(?P<plugin>[\w-]+))"
    r"/scripts/(?P<script>[\w/-]+\.(?:py|sh))\b"
)


def command_scripts(plugin_dir: Path, command: str) -> list[str]:
    """Return the plugin scripts one command runs, relative to ``scripts/``.

    Reads the command document, then the SKILL.md of each skill of the
    same plugin that the document hands over to. A command with none is a
    prompt for the model, and no Makefile target can run it.

    Shared helpers do not count: ``_vendored_*`` copies, and the names the
    catalog lists under ``helper_scripts``. Demonstrating one of those
    says nothing about the command.
    """
    document = plugin_dir / "commands" / f"{command}.md"
    text = document.read_text(encoding="utf-8")
    texts = [text]
    for name in re.findall(rf"Skill\({re.escape(plugin_dir.name)}:([\w-]+)\)", text):
        skill = plugin_dir / "skills" / name / "SKILL.md"
        if skill.exists():
            texts.append(skill.read_text(encoding="utf-8"))

    helpers = load_target_catalog()["helper_scripts"]
    return sorted(
        {
            match["script"]
            for source in texts
            for match in _SCRIPT_PATH.finditer(source)
            if match["plugin"] in (None, plugin_dir.name)
            and not match["script"].startswith("_")
            and match["script"] not in helpers
            and (plugin_dir / "scripts" / match["script"]).exists()
        }
    )


# A recipe line that runs nothing: it prints, comments, or sets the exit.
_INERT_LINE = re.compile(r"^@?-?\s*(?:echo\b|printf\b|exit\b|:|#|$)")
_ASSIGNMENT = re.compile(r"^(\w+)\s*[:?+]?=\s*(.*)$")
# What can make a target live: a program of the plugin, or a real tool. A
# variable counts, because `$(UV_RUN)` and `$(RUFF)` hold the tool.
_TOOL = re.compile(
    r"\bscripts/|(?:^|[\s@;])\./|\b(?:python3?|uv|node|npx|cargo|git)\s|\$\((?!CURDIR\b)[A-Z_]+\)"
)
_PATTERN_RULE = re.compile(r"^([^:=#\t]+):\s*([\w-]*%[\w-]*)\s*:(?!=)(.*)$")
_RULE = re.compile(r"^([a-zA-Z][\w-]*)\s*:(?![:=])([^#]*)(?:##\s*(.*))?")


class MakefileAnalyzer:
    """Analyze existing Makefile targets."""

    def __init__(self, makefile_path: Path):
        self.makefile_path = makefile_path
        self.targets = self._parse_targets()

    def _parse_targets(self) -> dict[str, dict[str, Any]]:
        """Parse each rule with its help text, prerequisites and recipe."""
        targets: dict[str, dict[str, Any]] = {}

        if not self.makefile_path.exists():
            return targets

        content = self.makefile_path.read_text(encoding="utf-8")
        variables: dict[str, list[str]] = {}
        current: dict[str, Any] | None = None
        line_num = 1
        for physical in re.split(r"(?<!\\)\n", content):
            line = physical.replace("\\\n", " ")
            assigned = _ASSIGNMENT.match(line)
            if assigned:
                variables[assigned[1]] = assigned[2].split()
            rule = _RULE.match(line)
            static = _PATTERN_RULE.match(line)
            if static:
                # `$(DEMOS): demo-%: ...` is one rule for each of the names.
                current = {
                    "line": line_num,
                    "description": "",
                    "prerequisites": static[3].split(),
                    "recipe": [],
                }
                for word in static[1].split():
                    for name in variables.get(word.strip("$()"), [word]):
                        targets[name] = {"name": name, **current}
            elif rule:
                name, prerequisites, description = rule.groups()
                current = targets.setdefault(
                    name,
                    {
                        "name": name,
                        "line": line_num,
                        "description": (description or "").strip(),
                        "prerequisites": [],
                        "recipe": [],
                    },
                )
                current["prerequisites"].extend(prerequisites.split())
            elif line.startswith("\t") and current is not None:
                current["recipe"].append(line.strip())
            elif line.strip() and not line.startswith("#"):
                current = None
            line_num += physical.count("\n") + 1

        for target in targets.values():
            target["prerequisites"] = [
                name
                for word in target["prerequisites"]
                for name in variables.get(word.strip("$()"), [word])
            ]
        return targets

    def runs_something(self, name: str) -> bool:
        """Whether a target, or one it depends on, runs more than ``echo``.

        A target defined only in an included ``.mk`` file is not seen
        here, and reads as running nothing.
        """
        return any(self._active_lines(name))

    def _active_lines(self, name: str) -> Iterator[str]:
        """Yield the recipe lines of a target and its prerequisites that act."""
        pending, seen = [name], set()
        while pending:
            target = self.targets.get(pending.pop())
            if target is None or target["name"] in seen:
                continue
            seen.add(target["name"])
            yield from (x for x in target["recipe"] if not _INERT_LINE.match(x))
            pending.extend(target["prerequisites"])

    def false_live_targets(self) -> list[str]:
        """Return targets labeled LIVE that list or count files and no more."""
        return sorted(
            name
            for name, target in self.targets.items()
            if "LIVE" in " ".join([target["description"], *target["recipe"]])
            and not any(_TOOL.search(line) for line in self._active_lines(name))
        )

    def get_missing_targets(self, required_targets: set[str]) -> set[str]:
        """Return the required targets that are absent or run nothing."""
        return {name for name in required_targets if not self.runs_something(name)}

    def text_only_targets(self) -> list[str]:
        """Return the demo and test targets that only print fixed text.

        ``echo "Skills: $$(ls ...)"`` prints a measurement, so it is not
        fixed text, though it still demonstrates no command.
        """
        return sorted(
            name
            for name, target in self.targets.items()
            if name.startswith(("demo-", "test-"))
            and not self.runs_something(name)
            and not any("$$(" in line for line in target["recipe"])
        )
