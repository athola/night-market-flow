"""AST-based knowledge extraction from Python source files."""

from __future__ import annotations

import ast
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from gauntlet.constants import MAX_DIFFICULTY
from gauntlet.models import KnowledgeEntry

# ---------------------------------------------------------------------------
# Category keyword mapping
# ---------------------------------------------------------------------------

_CATEGORY_KEYWORDS = {
    "business_logic": {"business", "rule", "calculate", "validate", "discount"},
    "data_flow": {"pipeline", "transform", "flow"},
    "api_contract": {"endpoint", "route", "handler"},
    "error_handling": {"error", "exception", "retry"},
}

_DEFAULT_CATEGORY = "architecture"

# ---------------------------------------------------------------------------
# Difficulty line-count thresholds
# ---------------------------------------------------------------------------

_DIFFICULTY_THRESHOLDS = [
    (10, 1),
    (30, 2),
    (60, 3),
    (100, 4),
]

# ---------------------------------------------------------------------------
# Branch node types that add complexity
# ---------------------------------------------------------------------------

_BRANCH_TYPES = (ast.If, ast.For, ast.While, ast.Try)
_DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def extract_from_file(
    file_path: Path, root: Path | None = None
) -> list[KnowledgeEntry]:
    """Parse a single Python file and return KnowledgeEntry objects.

    Paths in the entries are relative to *root*, which defaults to the
    enclosing repository (or the file's directory outside one). The gate
    matches them against staged file names, which are relative to it.

    Returns an empty list if the file does not exist or contains a
    syntax error.
    """
    if not file_path.exists():
        return []

    try:
        source = file_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(file_path))
    except (SyntaxError, OSError, UnicodeDecodeError):
        return []

    module_name = file_path.stem
    resolved = file_path.parent.resolve() / file_path.name
    root = (root or _repository_root(resolved.parent) or resolved.parent).resolve()
    relative = resolved.relative_to(root)
    # The path, not the stem: two `utils.py` files must not share ids.
    id_scope = relative.with_suffix("").as_posix()
    qualified: dict[ast.AST, str] = {}
    entries: list[KnowledgeEntry] = []

    # ast.walk is breadth first, so a parent is named before its children.
    for node in ast.walk(tree):
        prefix = qualified.get(node, "")
        if isinstance(node, _DEFINITIONS):
            prefix = f"{prefix}.{node.name}" if prefix else node.name
        for child in ast.iter_child_nodes(node):
            qualified[child] = prefix

        if isinstance(node, _DEFINITIONS):
            name = node.name
            # Skip private names except __init__
            if name.startswith("_") and name != "__init__":
                continue

            docstring = ast.get_docstring(node) or ""
            difficulty = _estimate_difficulty(node)
            category = _infer_category(docstring)
            entry_id = _stable_id(id_scope, prefix)
            extracted_at = datetime.now(timezone.utc).isoformat()

            entries.append(
                KnowledgeEntry(
                    id=entry_id,
                    category=category,
                    module=module_name,
                    concept=prefix,
                    detail=docstring,
                    difficulty=difficulty,
                    extracted_at=extracted_at,
                    source="code",
                    related_files=[relative.as_posix()],
                    tags=[],
                    consumers=[],
                )
            )

    return entries


def extract_from_directory(
    directory: Path,
    exclude_patterns: list[str] | None = None,
) -> list[KnowledgeEntry]:
    """Recursively extract KnowledgeEntry objects from all .py files.

    Skips files whose names match the pattern ``__*.py`` (dunder modules
    such as ``__init__.py`` and ``__main__.py``).

    Vendored and cache directories are skipped whole. The only caller,
    ``scripts/extractor.py``, points this at a project root, and a
    recursive walk that descends into ``.venv`` builds a knowledge base
    of the dependencies rather than the codebase.
    """
    entries: list[KnowledgeEntry] = []
    root = _repository_root(directory.resolve()) or directory.resolve()

    for py_file in sorted(directory.rglob("*.py")):
        if py_file.name.startswith("__"):
            continue
        relative_parent = py_file.parent.relative_to(directory)
        if any(_is_vendor_dir(part) for part in relative_parent.parts):
            continue
        if exclude_patterns and any(py_file.match(pat) for pat in exclude_patterns):
            continue
        entries.extend(extract_from_file(py_file, root))

    return entries


def legacy_id_map(entries: list[KnowledgeEntry]) -> dict[str, str]:
    """Map ids once derived from ``stem:name`` onto the ids of *entries*.

    An old id that several entries shared is left out, because the history
    recorded under it cannot be attributed to any one of them.
    """
    live = {entry.id for entry in entries}
    successors: dict[str, set[str]] = {}
    for entry in entries:
        old = _stable_id(entry.module, entry.concept.rsplit(".", 1)[-1])
        successors.setdefault(old, set()).add(entry.id)
    return {
        old: next(iter(new))
        for old, new in successors.items()
        if len(new) == 1 and old not in live
    }


def _repository_root(start: Path) -> Path | None:
    """Return the closest directory at or above *start* that holds ``.git``."""
    return next((p for p in (start, *start.parents) if (p / ".git").exists()), None)


_VENDOR_DIRS = frozenset(
    {"__pycache__", "node_modules", "site-packages", "venv", "build", "dist"}
)


def _is_vendor_dir(part: str) -> bool:
    """Report whether a directory holds code this project did not write.

    Any dot-prefixed directory counts, which covers ``.venv``, ``.git``,
    ``.tox`` and ``.mypy_cache`` without naming each one.
    """
    return part.startswith(".") or part in _VENDOR_DIRS


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _estimate_difficulty(node: ast.AST) -> int:
    """Estimate difficulty from line count and branching complexity."""
    end_lineno = getattr(node, "end_lineno", None)
    lineno = getattr(node, "lineno", None)
    if end_lineno is not None and lineno is not None:
        line_count = end_lineno - lineno
    else:
        line_count = 0

    difficulty = MAX_DIFFICULTY
    for threshold, level in _DIFFICULTY_THRESHOLDS:
        if line_count < threshold:
            difficulty = level
            break

    # Add 1 for any branch nodes found inside the definition
    has_branch = any(
        isinstance(child, _BRANCH_TYPES)
        for child in ast.walk(node)
        if child is not node
    )
    if has_branch:
        difficulty = min(difficulty + 1, MAX_DIFFICULTY)

    return difficulty


def _infer_category(docstring: str) -> str:
    """Map docstring keywords to a knowledge category."""
    lower = docstring.lower()
    for category, keywords in _CATEGORY_KEYWORDS.items():
        if any(kw in lower for kw in keywords):
            return category
    return _DEFAULT_CATEGORY


def _stable_id(module: str, name: str) -> str:
    """Return a 12-character hex ID derived from a module scope and a name."""
    return hashlib.sha256(f"{module}:{name}".encode()).hexdigest()[:12]
