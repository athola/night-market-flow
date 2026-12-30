#!/usr/bin/env python3
"""Convert Python SDK hooks to hookify rules.

Analyzes Python hook files and extracts patterns that can be expressed
as declarative hookify rules. Supports regex patterns, string matching,
and simple conditional logic.

Event mapping:
    PreToolUse/PostToolUse hooks are mapped to hookify events based
    on the fields their patterns target:
    - Patterns on "command" -> event: bash
    - Patterns on "file_path"/"content"/"new_text"/"old_text" -> event: file
    - Mixed or unknown fields -> event: bash (safe default)
    SessionStart -> event: prompt
    Stop -> event: stop

Usage:
    python hook_to_hookify.py <hook_file.py> [--output rules.md]
    python hook_to_hookify.py --scan <hooks_dir> [--output rules.md]
"""

from __future__ import annotations

import argparse
import ast
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

# Configurable thresholds for hook conversion decisions.
# Hooks with complexity > max are marked unconvertible.
# Patterns with confidence < min are filtered out.
DEFAULT_MAX_COMPLEXITY = 10
DEFAULT_MIN_CONFIDENCE = 0.7

# A hook that imports one of these does something no rule can express.
# ``urllib.parse`` is absent on purpose: it only takes strings apart.
NETWORK_MODULES = frozenset(
    {
        "aiohttp",
        "http.client",
        "httpx",
        "requests",
        "socket",
        "urllib.request",
        "urllib3",
    }
)
FILE_METHODS = frozenset(
    {"open", "read", "read_bytes", "read_text", "write", "write_bytes", "write_text"}
)
# Reading the payload and printing the verdict is how every hook works.
STANDARD_STREAMS = frozenset({"stdin", "stdout", "stderr"})

ALLOW_WORDS = frozenset({"allow", "approve"})
BLOCK_WORDS = frozenset({"block", "deny"})
# An allow that carries one of these still has something to tell the session.
MESSAGE_KEYS = frozenset({"additionalContext", "systemMessage"})
# Exit status with which a hook refuses the tool call.
BLOCKING_STATUS = 2


@dataclass
class ExtractedPattern:
    """A pattern extracted from a Python hook."""

    pattern_type: str  # regex, contains, equals, starts_with, ends_with
    pattern: str
    field: str = "command"  # command, content, file_path, user_prompt
    action: str = "warn"  # warn, block
    message: str = ""
    confidence: float = 1.0  # How confident we are in extraction
    source_line: int = 0
    group: int = 0  # Patterns of one group must all match


@dataclass
class HookAnalysis:
    """Analysis results for a Python hook file."""

    file_path: Path
    hook_type: str = ""  # PreToolUse, PostToolUse, etc.
    patterns: list[ExtractedPattern] = field(default_factory=list)
    convertible: bool = True
    reason: str = ""
    complexity_score: int = 0  # Higher = harder to convert


def _exit_argument(node: ast.expr) -> ast.expr | None:
    """Return what an ``exit`` call exits with, or None for any other node."""
    if not isinstance(node, ast.Call):
        return None
    name = node.func.attr if isinstance(node.func, ast.Attribute) else ""
    if isinstance(node.func, ast.Name):
        name = node.func.id
    if name not in ("exit", "SystemExit"):
        return None
    return node.args[0] if node.args else ast.Constant(value=None)


def _is_status(node: ast.expr | None, status: int) -> bool:
    """Tell whether *node* is that number. ``False`` equals 0 and is none."""
    return (
        isinstance(node, ast.Constant)
        and type(node.value) is int
        and node.value == status
    )


def _strings(node: ast.AST) -> set[str]:
    return {
        child.value
        for child in ast.walk(node)
        if isinstance(child, ast.Constant) and isinstance(child.value, str)
    }


def _is_allow_value(node: ast.expr | None) -> bool:
    """Tell whether returning or printing *node* lets the call through."""
    if node is None or _is_status(node, 0):
        return True
    if isinstance(node, ast.Constant):
        return node.value is None
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "dumps"
        and node.args
    ):
        node = node.args[0]
    if not isinstance(node, ast.Dict):
        return False
    words = _strings(node)
    if words & (BLOCK_WORDS | MESSAGE_KEYS):
        return False
    return not node.keys or bool(words & ALLOW_WORDS)


def _is_allow_statement(node: ast.stmt) -> bool:
    if isinstance(node, (ast.Pass, ast.Continue)):
        return True
    if isinstance(node, ast.Return):
        return _is_allow_value(node.value)
    value = node.exc if isinstance(node, ast.Raise) else None
    if isinstance(node, ast.Expr):
        value = node.value
    if value is None:
        return False
    status = _exit_argument(value)
    if status is not None:
        return _is_allow_value(status)
    return (
        isinstance(value, ast.Call)
        and isinstance(value.func, ast.Name)
        and value.func.id == "print"
        and len(value.args) == 1
        and _is_allow_value(value.args[0])
    )


def _blocks(body: list[ast.stmt]) -> bool:
    """Tell whether *body* refuses the tool call in a way that can be read."""
    for statement in body:
        for node in ast.walk(statement):
            if isinstance(node, ast.Return) and _is_status(node.value, BLOCKING_STATUS):
                return True
            if isinstance(node, ast.Call) and _is_status(
                _exit_argument(node), BLOCKING_STATUS
            ):
                return True
            if isinstance(node, ast.Dict) and any(
                isinstance(value, ast.Constant) and value.value in BLOCK_WORDS
                for value in node.values
            ):
                return True
    return False


def _names_used_as_dicts(tree: ast.AST) -> frozenset[str]:
    """Collect the variables a hook reads by key."""
    names = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Subscript)
            and isinstance(node.slice, ast.Constant)
            and isinstance(node.slice.value, str)
        ) or (
            isinstance(node, ast.Attribute) and node.attr in ("get", "items", "keys")
        ):
            if isinstance(node.value, ast.Name):
                names.add(node.value.id)
    return frozenset(names)


class HookAnalyzer(ast.NodeVisitor):
    """AST visitor to extract patterns from Python hooks."""

    def __init__(self, dict_names: frozenset[str] = frozenset()) -> None:
        self._dict_names = dict_names
        self._key_checks = 0
        self.allows_a_match = False
        self.patterns: list[ExtractedPattern] = []
        self.complexity = 0
        self.has_file_io = False
        self.has_network = False
        self.runs_programs = False
        self.unsupported_logic = False
        self._groups = 0
        self._inside_and = False

    def _add(self, pattern: ExtractedPattern) -> None:
        """Keep a pattern, in its own group unless an ``and`` joins it to others."""
        if not self._inside_and:
            self._groups += 1
        pattern.group = self._groups
        self.patterns.append(pattern)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        """Group the patterns of an ``and``. An ``or`` inside one has no rule."""
        if isinstance(node.op, ast.Or):
            before, keys = len(self.patterns), self._key_checks
            self.generic_visit(node)
            matched = len(self.patterns) > before
            if matched and (self._inside_and or self._key_checks > keys):
                self.unsupported_logic = True
            return
        outer, self._inside_and = self._inside_and, True
        if not outer:
            self._groups += 1
        self.generic_visit(node)
        self._inside_and = outer

    def visit_UnaryOp(self, node: ast.UnaryOp) -> None:
        """Note a negated check, which would convert to its opposite."""
        before, keys = len(self.patterns), self._key_checks
        self.generic_visit(node)
        if isinstance(node.op, ast.Not):
            self._key_checks = keys  # A missing key means there is nothing to check
            if len(self.patterns) > before:
                self.unsupported_logic = True

    def visit_If(self, node: ast.If) -> None:
        """Note what a match leads to, and a check that depends on another."""
        before, keys = len(self.patterns), self._key_checks
        self.visit(node.test)
        tested = len(self.patterns)
        asks_for_key = self._key_checks > keys
        if tested > before:
            if all(_is_allow_statement(statement) for statement in node.body):
                self.allows_a_match = True
            elif _blocks(node.body):
                for pattern in self.patterns[before:tested]:
                    pattern.action = "block"
        for statement in node.body:
            self.visit(statement)
        if before < tested < len(self.patterns):
            self.unsupported_logic = True
        if asks_for_key and len(self.patterns) == before:
            self.unsupported_logic = True
        for statement in node.orelse:
            self.visit(statement)

    def visit_Import(self, node: ast.Import) -> None:
        """Note imported modules a rule has no equivalent for."""
        for alias in node.names:
            self._note_module(alias.name)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        """Note ``from urllib import request`` and ``from requests import get``."""
        if node.module and not node.level:
            self._note_module(
                node.module, *(f"{node.module}.{alias.name}" for alias in node.names)
            )

    def _note_module(self, *names: str) -> None:
        roots = {name.split(".")[0] for name in names}
        if NETWORK_MODULES & (roots | set(names)):
            self.has_network = True
            self.complexity += 5
        if "subprocess" in roots:
            self.runs_programs = True
            self.complexity += 5

    def visit_Call(self, node: ast.Call) -> Any:
        """Visit function calls to detect patterns."""
        # Check for re.search, re.match, re.findall
        if isinstance(node.func, ast.Attribute):
            if node.func.attr in ("search", "match", "findall"):
                self._extract_regex_pattern(node)
            elif node.func.attr in ("startswith", "endswith"):
                self._extract_string_method(node)
            elif node.func.attr in FILE_METHODS and not (
                STANDARD_STREAMS & set(self._collect_names(node.func.value))
            ):
                self.has_file_io = True
                self.complexity += 2
        elif isinstance(node.func, ast.Name) and node.func.id == "open":
            self.has_file_io = True
            self.complexity += 2

        # Check for 'in' operator in comparisons (handled in visit_Compare)
        self.generic_visit(node)
        return node

    def visit_Compare(self, node: ast.Compare) -> Any:
        """Visit comparisons to detect string containment checks."""
        # The "run as a script" guard and the choice of tool are no check on
        # what the tool was given.
        if {"__name__", "tool_name"} & set(self._collect_names(node)):
            return node
        for op, comparator in zip(node.ops, node.comparators):
            if isinstance(op, ast.In) and self._holds_keys(comparator):
                self._key_checks += 1
            elif isinstance(op, ast.In):
                self._extract_contains_pattern(node, comparator)
            elif isinstance(op, ast.Eq):
                self._extract_equals_pattern(node, comparator)
        self.generic_visit(node)
        return node

    def _holds_keys(self, node: ast.expr) -> bool:
        """Tell whether ``in`` asks *node* for a key and not for some text."""
        if isinstance(node, ast.Name):
            return node.id in self._dict_names
        if isinstance(node, ast.Subscript):
            return (
                isinstance(node.slice, ast.Constant)
                and node.slice.value == "tool_input"
            )
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "keys":
                return True
            return node.func.attr == "get" and (
                any("tool_input" in _strings(argument) for argument in node.args[:1])
                or any(isinstance(argument, ast.Dict) for argument in node.args[1:])
            )
        return isinstance(node, ast.Dict)

    def _extract_regex_pattern(self, node: ast.Call) -> None:
        """Extract regex pattern from re.search/match call."""
        if len(node.args) >= 1:
            pattern_arg = node.args[0]
            if isinstance(pattern_arg, ast.Constant) and isinstance(
                pattern_arg.value, str
            ):
                self._add(
                    ExtractedPattern(
                        pattern_type="regex",
                        pattern=pattern_arg.value,
                        field=self._guess_field(node),
                        source_line=node.lineno,
                        confidence=0.9,
                    )
                )

    def _extract_string_method(self, node: ast.Call) -> None:
        """Extract startswith/endswith patterns."""
        if (
            isinstance(node.func, ast.Attribute)
            and len(node.args) >= 1
            and isinstance(node.args[0], ast.Constant)
        ):
            method = node.func.attr
            pattern = node.args[0].value
            self._add(
                ExtractedPattern(
                    pattern_type="starts_with"
                    if method == "startswith"
                    else "ends_with",
                    pattern=str(pattern),
                    field=self._guess_field(node),
                    source_line=node.lineno,
                    confidence=0.95,
                )
            )

    def _extract_contains_pattern(
        self, node: ast.Compare, comparator: ast.expr
    ) -> None:
        """Extract 'x in string' containment patterns."""
        if isinstance(node.left, ast.Constant) and isinstance(node.left.value, str):
            self._add(
                ExtractedPattern(
                    pattern_type="contains",
                    pattern=node.left.value,
                    field=self._guess_field(comparator),
                    source_line=node.lineno,
                    confidence=0.85,
                )
            )

    def _extract_equals_pattern(self, node: ast.Compare, comparator: ast.expr) -> None:
        """Extract equality comparison patterns."""
        if isinstance(comparator, ast.Constant) and isinstance(comparator.value, str):
            self._add(
                ExtractedPattern(
                    pattern_type="equals",
                    pattern=comparator.value,
                    field=self._guess_field(node.left),
                    source_line=node.lineno,
                    confidence=0.8,
                )
            )

    def _guess_field(self, node: ast.expr) -> str:
        """Guess which field a pattern applies to based on variable names."""
        # Try to find variable names in the AST
        names = self._collect_names(node)

        for name in names:
            name_lower = name.lower()
            if "command" in name_lower or "cmd" in name_lower:
                return "command"
            if "content" in name_lower or "text" in name_lower:
                return "content"
            if "path" in name_lower or "file" in name_lower:
                return "file_path"
            if "prompt" in name_lower:
                return "user_prompt"

        return "command"  # Default

    def _collect_names(self, node: ast.expr) -> list[str]:
        """Collect field names from an expression, subscript keys first.

        ``context["command"]`` names its field in the key. Read after the
        variable names, the key lost to ``context``, whose "text" made
        every subscripted command check a file-content rule.
        """
        keys = []
        names = []
        for child in ast.walk(node):
            if (
                isinstance(child, ast.Subscript)
                and isinstance(child.slice, ast.Constant)
                and isinstance(child.slice.value, str)
            ):
                keys.append(child.slice.value)
            elif isinstance(child, ast.Name):
                names.append(child.id)
            elif isinstance(child, ast.Attribute):
                names.append(child.attr)
        return keys + names


def analyze_hook(
    file_path: Path,
    max_complexity: int = DEFAULT_MAX_COMPLEXITY,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
) -> HookAnalysis:
    """Analyze a Python hook file and extract convertible patterns.

    Args:
        file_path: Path to the Python hook file
        max_complexity: Maximum allowed complexity score. Hooks with
            complexity above this value are marked unconvertible.
        min_confidence: Minimum confidence threshold. Patterns below
            this value are filtered out.

    Returns:
        HookAnalysis with extracted patterns and metadata
    """
    analysis = HookAnalysis(file_path=file_path)

    try:
        content = file_path.read_text()
        tree = ast.parse(content)
    except (SyntaxError, OSError) as e:
        analysis.convertible = False
        analysis.reason = f"Could not parse: {e}"
        return analysis

    # Detect hook type from filename or content
    analysis.hook_type = _detect_hook_type(file_path, content)

    if not analysis.hook_type:
        analysis.convertible = False
        analysis.reason = "Could not detect hook type"
        return analysis

    # Run AST analysis
    analyzer = HookAnalyzer(_names_used_as_dicts(tree))
    analyzer.visit(tree)

    # Filter patterns by confidence threshold
    analysis.patterns = [p for p in analyzer.patterns if p.confidence >= min_confidence]
    analysis.complexity_score = analyzer.complexity

    # Determine if fully convertible
    if analyzer.has_network:
        analysis.convertible = False
        analysis.reason = "Contains network calls - requires full Python hook"
    elif analyzer.runs_programs:
        analysis.convertible = False
        analysis.reason = "Runs other programs - requires full Python hook"
    elif analyzer.has_file_io:
        analysis.convertible = False
        analysis.reason = "Contains file I/O - requires full Python hook"
    elif analyzer.allows_a_match:
        analysis.convertible = False
        analysis.reason = "A check allows what it matches - a rule only warns or blocks"
    elif analyzer.unsupported_logic:
        analysis.convertible = False
        analysis.reason = "Negates, nests or combines its checks in a way no rule can"
    elif analyzer.complexity > max_complexity:
        analysis.convertible = False
        analysis.reason = "Too complex for declarative rules"
    elif not analysis.patterns:
        analysis.convertible = False
        analysis.reason = "No extractable patterns found"

    return analysis


def _detect_hook_type(file_path: Path, content: str) -> str:
    """Detect the hook type from filename or content."""
    name = file_path.stem.lower()

    # First match wins: each rule requires all of its tokens in the filename.
    name_rules = (
        (("pre", "tool"), "PreToolUse"),
        (("post", "tool"), "PostToolUse"),
        (("session", "start"), "SessionStart"),
        (("stop",), "Stop"),
    )
    for tokens, hook_type in name_rules:
        if all(token in name for token in tokens):
            return hook_type

    # Fall back to content hints for tool-use hooks.
    for marker in ("PreToolUse", "PostToolUse"):
        if marker in content:
            return marker

    return ""


def _detect_tool_event(analysis: HookAnalysis) -> str:
    """Detect the hookify event type from extracted pattern fields.

    PreToolUse and PostToolUse hooks can target different tools:
    Bash, Edit, Write, Read, etc. The hookify event model maps
    these to two categories:

    - "bash": for hooks targeting command execution (Bash tool).
      Detected when patterns reference the "command" field.
    - "file": for hooks targeting file operations (Edit, Write,
      MultiEdit, Read tools). Detected when patterns reference
      "file_path", "content", "new_text", or "old_text" fields.

    When a hook has patterns with mixed fields (some targeting
    commands, some targeting files), we fall back to "bash" since
    hookify rules can only have one event type per rule.

    This function only applies to PreToolUse and PostToolUse
    hooks. For SessionStart and Stop, the mapping is direct
    (prompt and stop, respectively).

    Args:
        analysis: Hook analysis with extracted patterns

    Returns:
        Hookify event string: "bash", "file", "prompt", or "stop"
    """
    # Direct mappings for non-tool-use hook types
    direct_map = {
        "SessionStart": "prompt",
        "Stop": "stop",
    }
    if analysis.hook_type in direct_map:
        return direct_map[analysis.hook_type]

    # For PreToolUse/PostToolUse, inspect pattern fields to
    # determine whether the hook targets bash commands or file
    # operations (Edit/Write/Read tools).
    file_fields = {"file_path", "content", "new_text", "old_text"}
    bash_fields = {"command"}

    has_file = False
    has_bash = False

    for pattern in analysis.patterns:
        if pattern.field in file_fields:
            has_file = True
        elif pattern.field in bash_fields:
            has_bash = True

    # If all patterns target file fields, use "file" event
    if has_file and not has_bash:
        return "file"

    # Default: "bash" covers command-targeting hooks and mixed
    # or indeterminate cases. This is the safe default because
    # most PreToolUse/PostToolUse hooks guard against dangerous
    # shell commands.
    return "bash"


def _yaml_single_quoted(text: str) -> str:
    """Quote for YAML, where a single-quoted scalar escapes ' as ''."""
    escaped = text.replace("'", "''")
    return f"'{escaped}'"


def generate_hookify_rule(analysis: HookAnalysis) -> str:
    """Generate the hookify rules that stand in for one hook.

    A rule matches when all of its conditions do, so checks that are
    independent in the hook each get a rule of their own.

    Args:
        analysis: Hook analysis results

    Returns:
        The rules in markdown format, one after another
    """
    if not analysis.convertible or not analysis.patterns:
        return ""

    groups: dict[int, list[ExtractedPattern]] = {}
    for pattern in analysis.patterns:
        groups.setdefault(pattern.group, []).append(pattern)
    name = analysis.file_path.stem.replace("_", "-")
    if len(groups) == 1:
        return _render_rule(analysis, name)
    return "\n\n".join(
        _render_rule(replace(analysis, patterns=patterns), f"{name}-{number}")
        for number, patterns in enumerate(groups.values(), 1)
    )


def _render_rule(analysis: HookAnalysis, name: str) -> str:
    """Write one rule that requires every pattern of *analysis*."""
    # Detect the appropriate hookify event by examining what
    # tool the hook targets (bash commands vs file operations)
    event = _detect_tool_event(analysis)

    # Build rule
    # ConfigLoader.load_rule requires name, enabled and event. Omitting
    # "enabled" meant every generated rule raised
    # ValueError: Missing required fields: enabled the moment anything tried
    # to load it, so the converter's whole output was unusable. The tests
    # did not catch it because they asserted substrings of the generated
    # text rather than loading the result.
    lines = [
        "---",
        f"name: {name}",
        "enabled: true",
        f"event: {event}",
    ]

    # Add pattern or conditions
    if len(analysis.patterns) == 1:
        p = analysis.patterns[0]
        if p.pattern_type == "regex":
            lines.append(f"pattern: {_yaml_single_quoted(p.pattern)}")
        else:
            lines.extend(
                [
                    "conditions:",
                    f"  - field: {p.field}",
                    f"    operator: {p.pattern_type}",
                    f"    pattern: {_yaml_single_quoted(p.pattern)}",
                ]
            )
    else:
        lines.append("conditions:")
        for p in analysis.patterns:
            lines.extend(
                [
                    f"  - field: {p.field}",
                    f"    operator: {p.pattern_type if p.pattern_type != 'regex' else 'regex_match'}",
                    f"    pattern: {_yaml_single_quoted(p.pattern)}",
                ]
            )

    lines.extend(
        [
            "action: warn",
            "---",
            "",
            f"Converted from: {analysis.file_path.name}",
            "",
            "**Review this rule before using.** Automated conversion may miss nuances.",
        ]
    )
    if any(pattern.action == "block" for pattern in analysis.patterns):
        lines.extend(
            [
                "",
                "The original hook blocks here. This rule only warns until",
                "`action` is changed to `block`.",
            ]
        )

    return "\n".join(lines)


def _parse_and_analyze(args: argparse.Namespace) -> list[HookAnalysis]:
    """Collect hook files and run analysis on each.

    Skips files whose names start with ``test_`` and any path containing
    ``/__pycache__/``.

    Args:
        args: Parsed CLI namespace (uses path, scan, verbose,
            max_complexity, min_confidence).

    Returns:
        List of HookAnalysis results, one per processed file.
    """
    if args.scan or args.path.is_dir():
        files = list(args.path.rglob("*.py"))
    else:
        files = [args.path]

    results = []
    for f in files:
        if f.name.startswith("test_") or "/__pycache__/" in str(f):
            continue

        analysis = analyze_hook(
            f,
            max_complexity=args.max_complexity,
            min_confidence=args.min_confidence,
        )
        results.append(analysis)

        if args.verbose:
            status = "✓" if analysis.convertible else "✗"
            print(f"{status} {f.name}: {len(analysis.patterns)} patterns")

    return results


def _write_output(rule_text: str, args: argparse.Namespace, converted: int) -> None:
    """Write the generated rule text to ``args.output``, or print it.

    Prints a confirmation line when writing to a file.

    Args:
        rule_text: Full rule text to output.
        args: Parsed CLI namespace (uses output).
        converted: Number of converted hooks, for the confirmation line.
    """
    if args.output:
        args.output.write_text(rule_text)
        print(f"Wrote {converted} rules to {args.output}")
    else:
        print(rule_text)


def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Convert Python SDK hooks to hookify rules"
    )
    parser.add_argument(
        "path",
        type=Path,
        help="Hook file or directory to analyze",
    )
    parser.add_argument(
        "--scan",
        action="store_true",
        help="Scan directory for all Python hooks",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        help="Output file for generated rules",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Show detailed analysis",
    )
    parser.add_argument(
        "--max-complexity",
        type=int,
        default=DEFAULT_MAX_COMPLEXITY,
        help=(
            f"Maximum complexity score for convertible hooks (default: {DEFAULT_MAX_COMPLEXITY})"
        ),
    )
    parser.add_argument(
        "--min-confidence",
        type=float,
        default=DEFAULT_MIN_CONFIDENCE,
        help=(
            "Minimum confidence threshold for extracted patterns "
            f"(default: {DEFAULT_MIN_CONFIDENCE})"
        ),
    )

    args = parser.parse_args()

    results = _parse_and_analyze(args)

    # Generate output
    output_lines = ["# Converted Hookify Rules\n"]
    converted = 0

    for analysis in results:
        if analysis.convertible and analysis.patterns:
            rule = generate_hookify_rule(analysis)
            if rule:
                output_lines.append(f"\n## {analysis.file_path.stem}\n")
                output_lines.append(rule)
                converted += 1
                continue
        # A dropped hook is a guard the user believes they still have.
        # Name it whether or not -v was given.
        reason = analysis.reason or "no rule could be generated"
        print(f"Not converted: {analysis.file_path}: {reason}", file=sys.stderr)

    _write_output("\n".join(output_lines), args, converted)

    print(f"\nSummary: {converted}/{len(results)} hooks convertible")
    return 0 if converted else 1


if __name__ == "__main__":
    sys.exit(main())
