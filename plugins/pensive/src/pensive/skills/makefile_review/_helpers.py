"""Helpers mixin: content access and target extraction utilities."""

from __future__ import annotations

import re
from typing import Any


class HelpersMixin:
    """Low-level utilities shared by all makefile analysis mixins."""

    def _get_makefile_content(self, context: Any) -> str:
        """Get makefile content from context."""
        content = context.get_file_content()
        return content if isinstance(content, str) else ""

    def _extract_targets(self, content: str) -> list[str]:
        """Extract target names from makefile content."""
        target_pattern = re.compile(r"^([a-zA-Z0-9_\-\.]+)\s*:", re.MULTILINE)
        return target_pattern.findall(content)
