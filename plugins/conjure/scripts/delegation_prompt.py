"""Prompt and file-context composition for delegation.

Split out of ``delegation_executor``: everything here turns a prompt and
a list of paths into the text and argv a CLI receives, and none of it
spawns a process. Imports flow one way: this module imports the service
contract and never imports ``Delegator``.
"""

from __future__ import annotations

import glob
import logging
import os
import re
from pathlib import Path

from scripts.delegation_services import ServiceConfig

try:
    from leyline.tokens import estimate_tokens
except ImportError:  # pragma: no cover

    def estimate_tokens(files: list[str], prompt: str = "") -> int:
        """Estimate tokens as fallback when leyline isn't installed."""
        total = len(prompt) // 4

        skip_dirs = {
            ".git",
            ".venv",
            "venv",
            "node_modules",
            "__pycache__",
            "dist",
            "build",
        }
        for p in files:
            path = Path(p)
            if path.is_file():
                try:
                    total += (
                        len(path.read_text(encoding="utf-8", errors="replace")) // 4
                    )
                except OSError:
                    pass
            elif path.is_dir():
                for child in path.rglob("*"):
                    if any(part in skip_dirs for part in child.relative_to(path).parts):
                        continue
                    if child.is_file():
                        try:
                            total += (
                                len(child.read_text(encoding="utf-8", errors="replace"))
                                // 4
                            )
                        except OSError:
                            pass

        return total


logger = logging.getLogger(__name__)

# Linux caps a single argv entry at MAX_ARG_STRLEN (128 KiB). A CLI without a
# file-reference syntax must carry file contents inside the prompt argument, so
# inlined context is bounded well below that ceiling and the remainder is
# reported as truncated rather than failing the exec with E2BIG.
MAX_INLINE_CONTEXT_BYTES = 96 * 1024

# The ceiling is per argv element, and the prompt is appended to the context
# in that same element. The overhead covers the terminating NUL, a
# ``--long-flag=`` prefix, the blank-line separator and the truncation note.
_MAX_ARG_STRLEN = 128 * 1024
_ARGV_OVERHEAD_BYTES = 256

# Below this much remaining budget a file cannot carry useful content, so the
# walk stops instead of emitting header-only blocks.
_MIN_INLINE_FILE_BYTES = 512


# Names that hold secrets by convention. File context goes to a third-party
# provider, so a match is refused when named directly and left out of an
# expanded directory.
_SECRET_NAME = re.compile(
    r"\.env(\..*)?|.*\.(pem|key|p12|pfx)|id_(rsa|dsa|ecdsa|ed25519)(\.pub)?"
    r"|credentials.*|.*\.secrets?|\.netrc|\.npmrc|\.pypirc"
    r"|\.git-credentials|\.pgpass|\.htpasswd|\.envrc",
    # A case-insensitive filesystem opens `.ENV` as `.env`.
    re.IGNORECASE,
)
# Directories whose every file is key material by convention.
_SECRET_DIRS = {".ssh", ".gnupg", ".aws", ".kube", ".docker"}


def _holds_secrets(path: Path, root: Path | None = None) -> bool:
    """Report whether ``path`` is secret by name, itself or what it links to.

    The filter judges the file that is read, not only the name it is read
    through: a ``notes.txt -> .env`` link is a secret. Directory names are
    judged from ``root`` down, or along the whole path when ``path`` was
    named by the caller.
    """
    for seen, base in (
        (path.absolute(), root.absolute() if root else None),
        (path.resolve(), root.resolve() if root else None),
    ):
        parts = seen.relative_to(base).parts if base else seen.parts
        if _SECRET_NAME.fullmatch(seen.name) or _SECRET_DIRS.intersection(parts):
            return True
    return False


def _expanded_file_is_safe(child: Path, root: Path) -> bool:
    """Report whether a file found by directory expansion may be sent."""
    # A symlink can point anywhere; only content under the root was asked for.
    if not child.resolve().is_relative_to(root.resolve()):
        return False
    return not _holds_secrets(child, root)


class ArgumentTooLongError(ValueError):
    """The file references do not fit this provider's argument."""


_WILDCARD = re.compile(r"[*?[]")


def _pattern_matches(pattern: str, skip_dirs: set[str]) -> list[Path]:
    """Expand a file pattern, holding each match to the directory filter.

    Matches are filtered as an expanded directory is, below the leading part
    of the pattern that has no wildcard.
    """
    fixed: list[str] = []
    for part in Path(pattern).parts:
        if _WILDCARD.search(part):
            break
        fixed.append(part)
    root = Path(*fixed) if fixed else Path(".")
    matched: list[Path] = []
    for found in sorted(glob.glob(pattern, recursive=True)):
        child = Path(found)
        if not child.is_file() or skip_dirs.intersection(child.relative_to(root).parts):
            continue
        if _expanded_file_is_safe(child, root):
            matched.append(child)
        else:
            logger.warning("secret or out-of-tree file, not sent: %s", child)
    return matched


def _iter_context_files(files: list[str]) -> list[Path]:
    """Expand the requested paths into a stable list of files to send.

    Raises:
        ValueError: a path the caller named is secret by name.

    """
    skip_dirs = {".git", ".venv", "venv", "node_modules", "__pycache__"}
    resolved: list[Path] = []
    for file_path in files:
        path = Path(file_path)
        if not path.exists() and _WILDCARD.search(file_path):
            matched = _pattern_matches(file_path, skip_dirs)
            if not matched:
                logger.warning("context pattern sent no file: %s", file_path)
            resolved.extend(matched)
            continue
        if not path.exists():
            # The model would be asked about a file it never receives.
            logger.warning("context file not found, not sent: %s", file_path)
            continue
        if _holds_secrets(path):
            raise ValueError(
                f"not sending {file_path}: its name marks it as holding secrets"
            )
        if path.is_file():
            resolved.append(path)
            continue
        if path.name in skip_dirs:
            logger.warning("dependency directory, not sent: %s", file_path)
            continue
        children: list[Path] = []
        for root, dirs, names in os.walk(path):
            # Prune in place: rglob would enter node_modules and .git
            # before the filter could reject each file.
            dirs[:] = [d for d in dirs if d not in skip_dirs]
            children.extend(Path(root, name) for name in names)
        for child in sorted(children):
            if not child.is_file():
                continue
            if _expanded_file_is_safe(child, path):
                resolved.append(child)
            else:
                logger.warning("secret or out-of-tree file, not sent: %s", child)
    return resolved


def _inline_context(files: list[str], limit: int | None = None) -> str:
    """Read file contents into a prompt block for CLIs without ``@path``.

    Reading the filesystem is a trust boundary, so unreadable files are
    skipped rather than aborting the delegation. The byte budget is an OS
    limit (see MAX_INLINE_CONTEXT_BYTES), and hitting it is reported in the
    prompt and the log instead of silently dropping context. ``limit`` is
    lower than the ceiling when the prompt sharing the argument needs room.
    """
    if limit is None:
        limit = MAX_INLINE_CONTEXT_BYTES
    blocks: list[str] = []
    used = 0
    truncated = False

    for path in _iter_context_files(files):
        remaining = limit - used
        if remaining <= _MIN_INLINE_FILE_BYTES:
            truncated = True
            break

        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            logger.warning("Skipping unreadable context file %s: %s", path, e)
            continue

        header = f"--- BEGIN FILE: {path} ---\n"
        footer = f"\n--- END FILE: {path} ---"
        budget = remaining - len(header.encode("utf-8")) - len(footer.encode("utf-8"))
        if budget <= 0:
            # The markers alone outgrow what is left, which a deep path can
            # do while `remaining` still clears _MIN_INLINE_FILE_BYTES. Skip
            # rather than slice: a negative bound counts from the end of the
            # file, so the tighter the budget the more it would admit, and
            # the argument would exceed the execve limit this ceiling exists
            # to stay under.
            truncated = True
            continue
        encoded = content.encode("utf-8")
        if len(encoded) > budget:
            # Carry as much of the file as fits rather than dropping it whole:
            # one oversized file must not yield a prompt with no context at all.
            content = encoded[:budget].decode("utf-8", errors="ignore")
            content += f"\n[file truncated at {budget} bytes]"
            truncated = True

        block = header + content + footer
        blocks.append(block)
        used += len(block.encode("utf-8")) + 1

    if truncated:
        logger.warning(
            "Inline context truncated at %d bytes; %d file(s) included",
            limit,
            len(blocks),
        )
        blocks.append(
            f"[context truncated at {limit} bytes; {len(blocks)} file(s) included]"
        )

    return "\n".join(blocks)


def _prompt_argv(service: ServiceConfig, prompt: str) -> list[str]:
    """Return the argv tail that delivers ``prompt`` as data, never as flags.

    Every CLI in the registry except the stdin one reads a dash-leading
    prompt as its own flag and answers with a help page, exiting 0. That
    is indistinguishable from an answer to a caller, and it needs no
    credential to trigger. The two escapes are not interchangeable:

    - a positional provider takes ``--``, which ends option parsing
    - a provider whose flag takes a value needs the value attached, as
      ``--prompt=<text>``, because ``--`` protects the next positional
      argument and not the flag's operand

    Both are applied only to a prompt that begins with a dash, so an
    ordinary call builds the argv it always built.
    """
    needs_escape = prompt.startswith("-")

    if service.prompt_flag is None:
        return ["--", prompt] if needs_escape else [prompt]

    if needs_escape and service.prompt_long_flag:
        return [f"{service.prompt_long_flag}={prompt}"]

    if needs_escape:
        # A flag provider with no long form has no third escape. Sending the
        # prompt bare reproduces the failure this function exists to stop:
        # the CLI reads it as its own flag and prints help at exit 0.
        raise ValueError(
            f"{service.name}: a dash-leading prompt cannot be escaped without "
            "prompt_long_flag; set it in the service config"
        )
    return [service.prompt_flag, prompt]


def _delivered_prompt(
    service: ServiceConfig,
    prompt: str,
    files: list[str] | None,
) -> str:
    """Build the prompt text as the service will receive it, files included.

    Shared by ``build_command`` and ``execute`` so the argv form and the stdin
    form cannot drift: a stdin-delivering service must send exactly what an
    argv-delivering one would have carried.
    """
    if files:
        return _compose_prompt_with_files(service, prompt, files)
    return prompt


def _compose_prompt_with_files(
    service: ServiceConfig,
    prompt: str,
    files: list[str],
) -> str:
    """Attach file context to a prompt using the service's own convention."""
    if service.inline_files:
        room = _MAX_ARG_STRLEN - _ARGV_OVERHEAD_BYTES - len(prompt.encode("utf-8"))
        context = _inline_context(files, max(0, min(MAX_INLINE_CONTEXT_BYTES, room)))
        return f"{context}\n\n{prompt}" if context else prompt

    # One reference per file: a directory glob would be expanded by the CLI,
    # past the secret filter.
    file_refs = " ".join(f"@{path}" for path in _iter_context_files(files))
    if not file_refs:
        return prompt
    composed = f"{file_refs} {prompt}"
    if len(composed.encode("utf-8")) > _MAX_ARG_STRLEN - _ARGV_OVERHEAD_BYTES:
        raise ArgumentTooLongError(
            f"{service.name}: the file references are too long for one "
            "argument; name fewer files or a smaller directory"
        )
    return composed
