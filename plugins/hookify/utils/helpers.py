"""Helper utilities for hookify operations."""

import re
from pathlib import Path

from hookify.core.config_loader import VALID_EVENT_TYPES


def format_rule_name(name: str) -> str:
    """Format a rule name to kebab-case.

    Args:
        name: Raw rule name

    Returns:
        Formatted kebab-case name

    Examples:
        >>> format_rule_name("Block Dangerous RM")
        'block-dangerous-rm'
        >>> format_rule_name("Warn console.log")
        'warn-console-log'
    """
    # Convert to lowercase
    name = name.lower()

    # Replace non-alphanumeric with hyphens
    name = re.sub(r"[^a-z0-9]+", "-", name)

    # Remove leading/trailing hyphens
    name = name.strip("-")

    # Collapse multiple hyphens
    name = re.sub(r"-+", "-", name)

    return name


def get_project_root() -> Path:
    """Get the project root directory.

    Returns:
        Path to project root (directory containing .git or .claude)

    Raises:
        FileNotFoundError: If no project root found
    """
    current = Path.cwd()

    # Walk up directory tree looking for .git or .claude
    for parent in [current, *current.parents]:
        if (parent / ".git").exists() or (parent / ".claude").exists():
            return parent

    # Default to current directory if no markers found
    return current


def validate_event_type(event: str) -> bool:
    """Return True if ``event`` is one of Claude Code's hook event names.

    See ``VALID_EVENT_TYPES`` for the canonical list (``PreToolUse``,
    ``PostToolUse``, ``Stop``, etc.).
    """
    return event in VALID_EVENT_TYPES


def validate_action_type(action: str) -> bool:
    """Return True if ``action`` is ``"warn"`` or ``"block"``.

    These are the only two enforcement modes a hook rule may emit.
    """
    valid_actions = {"warn", "block"}
    return action in valid_actions
