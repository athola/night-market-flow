#!/usr/bin/env python3
"""PermissionRequest hook for workflow automation.

This hook implements permission auto-approval for safe operations
and auto-denial for dangerous patterns.

Claude Code 2.0.54+ supports PermissionRequest hooks that can:
- Auto-approve safe operations (bypasses permission dialog)
- Auto-deny dangerous commands with explanations
- Modify inputs before approval (e.g., adding safety flags)

Security Model:
- Allowlist approach with denylist override
- Dangerous patterns ALWAYS checked first
- Safe patterns use conservative matching
- Unknown commands default to showing dialog

Usage:
    Add to .claude/settings.json:
    {
        "hooks": {
            "PermissionRequest": [{
                "command": "python plugins/conserve/hooks/permission_request.py"
            }]
        }
    }
"""

from __future__ import annotations

import json
import logging
import posixpath
import re
import shlex
import sys
from dataclasses import dataclass
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class PermissionDecision(Enum):
    """Possible permission decisions."""

    ALLOW = "allow"
    DENY = "deny"
    ASK = "ask"  # Show dialog (default)


@dataclass
class Decision:
    """Permission decision with optional message."""

    behavior: PermissionDecision
    message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to hook output format."""
        result: dict[str, Any] = {"behavior": self.behavior.value}
        if self.message:
            result["message"] = self.message
        return result


# ============================================================================
# Pattern Definitions
# ============================================================================

# A reader that opens the next command in the line, not a word inside a
# flag: `\bgrep` alone matched `git log --grep`. `git show` and
# `git cat-file` print a committed file from `<rev>:<path>`.
_READER_START = (
    r"(?:^|[|;&]\s*)(?:cat|head|tail|grep|rg|ag|git\s+(?:show|cat-file))\b[^|;&]*"
)
# A credential file named as a path token: bare, quoted, after a '/', a
# `<` redirect, a `<rev>:` prefix or an `=`. The names are the files
# cat's own rules below deny (`.env` variants, `*credentials*` files)
# plus the netrc, npm, PyPI, Postgres and Vault token files, shell
# history (secrets typed on a command line) and private SSH keys (`.pub`
# is not one). A bare search word is not a file: `get_credentials` and
# `os.environ` do not match, while `get_credentials.py` does, as it
# does for cat.
_CRED_NAME = (
    r"(?:[\w.-]*\.env(?:\.[\w.-]+)?|\.envrc"
    r"|(?:[\w.-]*[.-])?credentials(?:\.[\w.-]+)?|[\w.-]*credentials\.[\w.-]+"
    r"|[._]netrc|\.npmrc|\.pypirc|\.pgpass|\.vault-token|\.(?:zsh|bash)_history"
    r"|id_(?:rsa|dsa|ecdsa|ed25519))"
)
_CRED_PATH = rf"(?:(?<=\s)|(?<=/)|(?<=['\"<:=])){_CRED_NAME}(?=\s|$|['\"])"
# `git diff` and `git log -p` print a file named as a pathspec, with or
# without a `--` before it. The value of a search option (`--grep`, `-S`,
# `-G`) is a pattern, not a path, so a bare value is excluded. A quoted
# or clustered value (`--grep '.env'`, `-pG .env`) is still denied:
# telling it from a pathspec takes a real argv parse.
_GIT_PATHSPEC = (
    r"(?:^|[|;&]\s*)git\s+(?:diff|log)\b[^|;&]*"
    r"(?<!--grep )(?<!--grep=)(?<!-S )(?<!-G )"
)

# Directories under a home directory, without their leading dot, whose
# files hold tokens. Hugging Face's cache holds models too, so only its
# token file is named.
_CREDENTIAL_HOME_PATHS = (
    "aws",
    "azure",
    "config/gh",
    "config/glab-cli",
    "config/gcloud",
    "cache/huggingface/token",
    "docker",
    "kube",
    "gnupg",
)

# A download piped into a shell: by name or path, alone or behind a wrapper
# that runs its argument. The shell name must end there, so `sha256sum` and
# `shellcheck` are not shells.
_WRAPPER = (
    r"(?:(?:[\w./-]*/)?(?:sudo|env|nohup|exec|time|command|nice)"
    r"(?:\s+-[^\s|;&]*)*\s+|\w+=[^\s|;&]*\s+)*"
)
_PIPED_SHELL = rf"\|&?\s*{_WRAPPER}(?:[\w./-]*/)?(?:ba|z|da|k)?sh(?![\w.-])"

# DANGEROUS patterns - always deny these
# Order matters: more specific patterns should come first
DANGEROUS_PATTERNS: list[tuple[str, str]] = [
    # Destructive file operations
    (r"rm\s+-rf\s+/(?!\S)", "Blocked: recursive delete on root"),
    (r"rm\s+-rf\s+/\*", "Blocked: recursive delete on root"),
    # Any operand of the same command (the loop stops at ; & |) that is
    # the home directory, a glob over it, or a path
    # that climbs to it or above. A real subpath such as ~/proj/build is
    # left to the dialog.
    (
        r"rm\s+-rf\s+(?:[^\s;&|]+\s+)*(?:~|\$\{?HOME\}?)(?:/?(?:[.*?{},]+|\.\[!\.\]\*)?/?|/(?:[^\s;&|)<>]*/)?\.\.(?:/[^\s;&|)<>]*)?)(?=[\s;&|)<>]|$)",
        "Blocked: recursive delete on home",
    ),
    # Privilege escalation
    (r"^sudo\s+", "Blocked: sudo requires explicit approval"),
    (r"\|\s*sudo\s+", "Blocked: piped sudo is dangerous"),
    # Remote code execution
    (rf"curl\s+.*{_PIPED_SHELL}", "Blocked: pipe-to-shell pattern"),
    (rf"wget\s+.*{_PIPED_SHELL}", "Blocked: pipe-to-shell pattern"),
    # Any redirect, from any descriptor, to an absolute path other than
    # /dev/null.
    (r"curl\s+.*>>?\s*/(?!dev/null(?:[\s;&|)]|$))", "Blocked: curl to root path"),
    # Fork bombs and resource exhaustion
    (r":\(\)\{.*:\|:.*\}", "Blocked: fork bomb detected"),
    (r"while\s+true\s*;\s*do.*done", "Blocked: infinite loop pattern"),
    # Credential exposure
    (r"cat\s+.*\.env", "Blocked: potential credential exposure"),
    (r"cat\s+.*credentials", "Blocked: potential credential exposure"),
    (r"cat\s+.*/\.ssh/", "Blocked: SSH key exposure"),
    # Every reader, cat included, is denied a credential file by name.
    # cat's two rules above go further and match `.env` or `credentials`
    # anywhere in its arguments, a search word included, which is too
    # broad for grep and rg, whose first operand is a pattern.
    (rf"{_READER_START}{_CRED_PATH}", "Blocked: potential credential exposure"),
    (rf"{_GIT_PATHSPEC}{_CRED_PATH}", "Blocked: potential credential exposure"),
    (rf"{_READER_START}/\.ssh(?=/|\s|$|['\"])", "Blocked: SSH key exposure"),
    # Tools keep tokens in files with ordinary names (gh's hosts.yml,
    # docker's config.json), so the directory is the signal, not the name.
    (
        # Anchored to a home directory: a project's own `.docker/` or
        # `infra/.aws/` holds config, not credentials.
        rf"{_READER_START}(?:~|\$\{{?HOME\}}?|/root|/(?:Users|home)/[^/\s]+)"
        rf"/\.(?:{'|'.join(_CREDENTIAL_HOME_PATHS)})"
        r"(?=/|\s|$|['\"])",
        "Blocked: credential directory exposure",
    ),
    # Git dangerous operations
    (r"git\s+push\s+.*--force\s+origin\s+(main|master)", "Blocked: force push to main"),
    (r"git\s+reset\s+--hard\s+origin/", "Blocked: hard reset from remote"),
]

# A device file read as an operand or a redirect: `/dev/zero` never ends.
_DEVICE_OPERAND = r"(?:.*[\s<])?['\"]?/dev/"

# SAFE patterns - auto-approve these
# These are read-only or low-risk operations
SAFE_PATTERNS: list[str] = [
    # File system inspection (read-only)
    r"^ls(\s|$)",
    r"^pwd$",
    # A device file (`/dev/zero`) or follow mode never returns, so it
    # burns the Bash timeout instead of being approved.
    # getopt accepts any unambiguous prefix, so `--fol` is `--follow`.
    r"^cat\s+(?!.*\.env|.*credentials|.*\.ssh|" + _DEVICE_OPERAND + ")",
    r"^head\s+(?!" + _DEVICE_OPERAND + ")",
    r"^tail\s+(?!(?:.*\s)?(?:-\w*[fF]|--fo?l?l?o?w?\b)|" + _DEVICE_OPERAND + ")",
    r"^wc\s+(?!" + _DEVICE_OPERAND + ")",
    # -C/--compile writes a compiled magic file.
    r"^file\s+(?!(?:.*\s)?-\w*C|.*--compile)",
    r"^stat\s+",
    r"^realpath\s+",
    r"^dirname\s+",
    r"^basename\s+",
    # Search operations (read-only)
    r"^grep\s+(?!" + _DEVICE_OPERAND + ")",
    r"^rg\s+",
    r"^ag\s+",
    # find is read-only only without an action: -delete, -exec and friends
    # run or remove things, and -fprint/-fls write files.
    r"^find\s+(?!.*\s-(delete|exec|execdir|ok|okdir|fprint|fprint0|fprintf|fls)\b)"
    r".*-(name|type)\s+",
    r"^which\s+",
    r"^whereis\s+",
    r"^type\s+",
    # Git read operations
    r"^git\s+status(\s|$)",
    r"^git\s+log(\s|$)",
    r"^git\s+diff(\s|$)",
    # Listing flags only: -d/-D/-m/-c delete, rename or copy, and a bare
    # name creates a branch.
    r"^git\s+branch(\s+(-a|-r|-v|-vv|--all|--remotes|--list|--verbose"
    r"|--show-current|--merged|--no-merged))*$",
    r"^git\s+show(\s|$)",
    r"^git\s+remote\s+-v$",
    r"^git\s+rev-parse(\s|$)",
    r"^git\s+describe(\s|$)",
    # A manual page, with an optional section and no options: -P/--pager
    # and -H/--html name a program for man to run.
    r"^man\s+(?:\d\w*\s+)?[\w.:+-]+$",
    # Help for a bare command or a known tool's subcommand. A help flag
    # after an operand is not help everywhere: BSD rm takes `--help` in
    # `rm build --help` as a file name and removes `build`.
    r"^[\w.-]+\s+--help$",
    r"^(git|uv|npm|pip|cargo|gh|docker|kubectl|claude|make)\s+[a-z][\w-]*\s+--help$",
    # -h is help only for tools where it means help; `shutdown -h` halts.
    r"^(git|uv|npm|pip|cargo|gh|docker|kubectl|claude|make|pytest|ruff|rg)\s+-h$",
    r"^help\s+",
    # Environment inspection. Only named variables that never hold a
    # secret: `env`, `printenv` and `echo $ANY_KEY` put API keys in the
    # transcript, so they fall through to the dialog.
    r"^echo\s+\$\{?(PATH|HOME|PWD|SHELL|USER|TERM|LANG|TMPDIR|VIRTUAL_ENV)\}?$",
    # Python/Node read operations
    r"^python\s+--version$",
    r"^python3\s+--version$",
    r"^node\s+--version$",
    r"^npm\s+--version$",
    r"^uv\s+--version$",
    r"^pip\s+--version$",
    # Package info (read-only)
    r"^pip\s+show\s+",
    r"^npm\s+list(\s|$)",
    r"^uv\s+pip\s+list(\s|$)",
]


_REDUNDANT_PATH_SEGMENT = re.compile(r"/(?:\.?/)+")
# A home directory as the shell spells one at the start of a word.
_HOME_TOKEN = re.compile(r"^(?:~|\$\{?HOME\}?)(?=/|$)")
_PSEUDO_HOME = "/home/~"


def _resolve_path(word: str) -> str:
    """Resolve `.` and `..` in a path word as the kernel would, on text only.

    A home token stands for a directory one level under /home, so `~/..`
    reaches a sibling home as it does on disk, and the outcome does not
    depend on where this process's HOME points. Relative words are left
    alone: their meaning depends on a working directory not known here.
    """
    home = _HOME_TOKEN.match(word)
    if home:
        word = _PSEUDO_HOME + word[home.end() :]
    elif not word.startswith("/"):
        return word
    resolved = posixpath.normpath(word)
    if word.endswith("/") and not resolved.endswith("/"):
        resolved += "/"
    if resolved == _PSEUDO_HOME or resolved.startswith(_PSEUDO_HOME + "/"):
        resolved = "~" + resolved[len(_PSEUDO_HOME) :]
    return resolved


_CREDENTIAL_PATH = re.compile(
    rf"^(?:~|/root|/(?:Users|home)/[^/]+)/\.(?:{'|'.join(_CREDENTIAL_HOME_PATHS)})"
    r"(?:/|$)",
    re.IGNORECASE,
)


def _names_credential_path(word: str) -> bool:
    """Whether a shell word is a path inside a credential directory."""
    return bool(_CREDENTIAL_PATH.match(_resolve_path(word)))


_HOME_DIRECTORY = re.compile(r"^(?:~|/root|/(?:Users|home)/[^/]+)(?:/(.*))?$", re.I)
# A home's own directories that hold a credential directory: `.config`
# holds gh's, `.cache` holds Hugging Face's.
_CREDENTIAL_ANCESTORS = frozenset(
    {""}
    | {
        "." + "/".join(parts[:depth])
        for parts in (path.split("/") for path in _CREDENTIAL_HOME_PATHS)
        for depth in range(1, len(parts))
    }
)


def _holds_credential_directory(word: str) -> bool:
    """Whether a path word is a home, or a directory above a credential one."""
    resolved = _resolve_path(word).rstrip("/") or "/"
    if resolved.lower() in ("/", "/users", "/home"):
        return True
    home = _HOME_DIRECTORY.match(resolved)
    if home is None:
        return False
    return (home.group(1) or "").lower() in _CREDENTIAL_ANCESTORS


def check_dangerous(command: str) -> Decision | None:
    """Check if command matches dangerous patterns.

    Args:
        command: The command string to check.

    Returns:
        Decision to deny if dangerous, None otherwise.

    """
    # `~/.config/./gh` and `~/.config//gh` name the same directory as
    # `~/.config/gh`. This covers those two spellings in the raw text only:
    # quotes and `..` are handled by the passes in evaluate_permission, and
    # a glob or variable is caught only by check_safe refusing to approve.
    collapsed = _REDUNDANT_PATH_SEGMENT.sub("/", command)
    for pattern, message in DANGEROUS_PATTERNS:
        if re.search(pattern, collapsed, re.IGNORECASE):
            logger.info("Dangerous pattern matched: %s", pattern)
            return Decision(PermissionDecision.DENY, message)
    return None


# Shell metacharacters that indicate command chaining: never auto-approve.
#
# A newline separates commands exactly as a semicolon does, and omitting it
# here was a bypass rather than a gap: ``check_safe`` matches with
# ``re.match``, which anchors only at the start, and ``^ls(\s|$)`` accepts a
# newline through ``\s``. ``ls\nrm -rf ./important_dir`` therefore
# auto-approved on the strength of its first token.
_CHAIN_CHARS = re.compile(r"[;|&`(\n\r>]|\$\(")

# Options that make a read-only command write a file or run a program:
# `git diff --output=FILE` writes, `rg --pre CMD` executes CMD per file,
# `git diff --ext-diff` runs the external diff the repo configures,
# `git diff --no-index` reads any two paths outside the repo,
# `ag --pager CMD` pipes results through CMD, and `rg --hostname-bin CMD`
# runs CMD to fill in hyperlinks.
_WRITE_OR_EXEC_OPTIONS = (
    "--output",
    "--pre",
    "--ext-diff",
    "--no-index",
    "--pager",
    "--hostname-bin",
    # git runs the configured textconv filter, or gpg.
    "--textconv",
    "--show-signature",
)


def _writes_or_executes(word: str) -> bool:
    """Whether a shell word is one of those options, or a prefix of one.

    git accepts any unambiguous prefix, so `--outpu=FILE` writes FILE. An
    ambiguous prefix counts too, which only shows a dialog for a command
    git would reject anyway.
    """
    name = word.split("=", 1)[0]
    return len(name) > len("--") and any(
        option.startswith(name) for option in _WRITE_OR_EXEC_OPTIONS
    )


# The options each command may carry and still be approved. Anything else
# goes to the dialog, so an option that reads a list of files, loads a
# rule file, runs a program or writes is left out by not being listed. A
# long option must be spelled in full.
@dataclass(frozen=True)
class _Options:
    # Short option letters that take no value.
    letters: str = ""
    # Short option letters whose value is attached or is the next word.
    value_letters: str = ""
    # Long options that take no value, or one only after `=`.
    long: frozenset[str] = frozenset()
    # Long options whose value may also be the next word.
    long_values: frozenset[str] = frozenset()
    # Whether `-20` is a count.
    numbers: bool = False


def _long(names: str) -> frozenset[str]:
    return frozenset(f"--{name}" for name in names.split())


_GREP_OPTIONS = _Options(
    letters="EFGPivwxcLloqsbHhnTZzaIrRUy",
    value_letters="efmABCdD",
    long=_long(
        "extended-regexp fixed-strings basic-regexp perl-regexp ignore-case"
        " no-ignore-case invert-match word-regexp line-regexp count color colour"
        " files-without-match files-with-matches only-matching quiet silent"
        " no-messages byte-offset with-filename no-filename line-number"
        " initial-tab null null-data text recursive dereference-recursive"
        " line-buffered binary help version context"
    ),
    long_values=_long(
        "regexp file max-count after-context before-context include exclude"
        " exclude-dir label directories devices binary-files"
    ),
    numbers=True,
)
_RG_OPTIONS = _Options(
    letters=".FHILNPSUabchilnopqsuvwx0V",
    value_letters="eftTgmABCEMrjd",
    long=_long(
        "line-number no-line-number ignore-case case-sensitive smart-case"
        " fixed-strings invert-match word-regexp line-regexp count"
        " count-matches files-with-matches files-without-match only-matching"
        " quiet with-filename no-filename no-heading heading hidden no-ignore"
        " no-ignore-vcs no-ignore-parent follow json stats vimgrep column"
        " files type-list trim pretty null multiline multiline-dotall pcre2"
        " no-messages unrestricted text binary byte-offset passthru crlf"
        " help version"
    ),
    long_values=_long(
        "regexp file glob iglob type type-not type-add max-count context"
        " after-context before-context encoding max-columns replace threads"
        " max-depth max-filesize color colors sort sortr"
    ),
)
_AG_OPTIONS = _Options(
    letters="ABCQaciflnosStuUvwHrR0",
    value_letters="GgmW",
    long=_long(
        "all-text all-types case-sensitive ignore-case smart-case count"
        " files-with-matches files-without-matches literal word-regexp"
        " invert-match hidden unrestricted nocolor color nogroup group"
        " numbers nonumbers noheading heading column follow only-matching"
        " after before context skip-vcs-ignores one-device help version"
    ),
    long_values=_long("file-search-regex max-count width depth ignore"),
    numbers=True,
)

_OPTIONS: dict[str, _Options] = {
    "cat": _Options(
        letters="AbeEnstTuv",
        long=_long(
            "show-all number-nonblank show-ends number squeeze-blank show-tabs"
            " show-nonprinting help version"
        ),
    ),
    "head": _Options(
        letters="qvz",
        value_letters="nc",
        long=_long("quiet silent verbose zero-terminated help version"),
        long_values=_long("lines bytes"),
        numbers=True,
    ),
    "tail": _Options(
        letters="qvzr",
        value_letters="nc",
        long=_long("quiet silent verbose zero-terminated help version"),
        long_values=_long("lines bytes"),
        numbers=True,
    ),
    "wc": _Options(
        letters="cmlwL",
        long=_long("bytes chars lines words max-line-length total help version"),
    ),
    "file": _Options(
        letters="biIhLkrN0E",
        long=_long(
            "brief mime mime-type mime-encoding no-dereference dereference"
            " keep-going raw no-pad print0 help version"
        ),
    ),
    "stat": _Options(
        letters="LftxrnqF",
        value_letters="c",
        long=_long("dereference file-system terse help version"),
        long_values=_long("format printf"),
    ),
    "realpath": _Options(
        letters="emsqzLP",
        long=_long(
            "canonicalize-existing canonicalize-missing no-symlinks strip quiet"
            " zero logical physical relative-to relative-base help version"
        ),
    ),
    "dirname": _Options(letters="z", long=_long("zero help version")),
    "basename": _Options(
        letters="az",
        value_letters="s",
        long=_long("multiple zero help version"),
        long_values=_long("suffix"),
    ),
    "grep": _GREP_OPTIONS,
    "rg": _RG_OPTIONS,
    "ag": _AG_OPTIONS,
    "pip show": _Options(letters="fvq", long=_long("files verbose quiet help")),
    "npm list": _Options(
        letters="ag",
        long=_long("all global json long parseable prod dev depth omit help"),
    ),
    "uv pip list": _Options(
        letters="qve",
        long=_long("outdated editable strict quiet verbose help"),
        long_values=_long("format exclude"),
    ),
}

# find's expression words. `-files0-from` reads a list of files, and the
# actions that run, delete or write are left out.
_FIND_FLAGS = frozenset(
    "-L -H -P -print -print0 -prune -empty -not -o -a -and -or -xdev -mount"
    " -depth -quit -ls -follow -readable -writable -executable -nouser"
    " -nogroup".split()
)
_FIND_VALUES = frozenset(
    "-name -iname -type -xtype -path -ipath -wholename -regex -iregex"
    " -regextype -maxdepth -mindepth -size -mtime -mmin -ctime -cmin -atime"
    " -amin -newer -user -group -perm -links -printf".split()
)


def _find_is_listed(args: list[str]) -> bool:
    words = iter(args)
    for word in words:
        if word in _FIND_VALUES:
            next(words, None)
        elif word.startswith("-") and word not in _FIND_FLAGS:
            return False
    return True


def _cluster_is_listed(cluster: str, spec: _Options) -> tuple[bool, bool]:
    """Read a short cluster. Returns (listed, takes the next word)."""
    for index, letter in enumerate(cluster):
        if letter in spec.value_letters:
            return True, index == len(cluster) - 1
        if letter not in spec.letters:
            # `grep -A3`, `ag -C3`: the rest of the word is a count.
            return spec.numbers and cluster[index:].isdigit(), False
    return True, False


def _args_are_listed(words: list[str], spec: _Options) -> bool:
    """Whether every option among a command's arguments is one *spec* allows."""
    args = iter(words)
    for word in args:
        if word == "--":
            break
        if word.startswith("--"):
            option, separator, _ = word.partition("=")
            if option in spec.long_values:
                if not separator:
                    next(args, None)
            elif option not in spec.long:
                return False
        elif word.startswith("-") and len(word) > 1:
            if spec.numbers and word[1:].isdigit():
                continue
            listed, takes_next = _cluster_is_listed(word[1:], spec)
            if not listed:
                return False
            if takes_next:
                next(args, None)
    return True


def _options_are_listed(words: list[str]) -> bool:
    """Whether every option of a checked command is one its list allows."""
    lowered = [word.lower() for word in words[:3]]
    if lowered[0] == "find":
        return _find_is_listed(words[1:])
    for name, spec in _OPTIONS.items():
        size = len(name.split())
        if " ".join(lowered[:size]) == name:
            return _args_are_listed(words[size:], spec)
    return True


# A git pretty format that asks gpg to check a signature.
_SIGNATURE_FORMAT = re.compile(r"%G[?GSKFPT]")


def _options_are_safe(words: list[str]) -> bool:
    """Whether no option of a command reads, runs or writes beyond its job."""
    if words[0].lower() == "git" and any(map(_SIGNATURE_FORMAT.search, words[1:])):
        return False
    return _options_are_listed(words) and not any(
        _writes_or_executes(word) for word in words[1:]
    )


# What the shell leaves alone: an escaped character, or a quoted string.
_LITERAL_TEXT = re.compile(r"""\\.|'[^']*'|"(?:\\.|[^"\\])*\"""", re.DOTALL)
# Outside quotes, a brace or a `$` that opens a name, `${`, `$'` or `$"`.
_ASSEMBLED = re.compile(r"""\{|\$[\w{'"@*#?!$-]""")


def _shell_assembles_a_word(command: str) -> bool:
    """Whether the shell builds a word this hook cannot read from the text.

    `--{output=x,stat}`, `$'--output=x'` and `$FLAG` each become an option
    that no check on the text sees. A literal keeps its first character,
    so that the quote in `$'...'` still follows its dollar sign.
    """
    return bool(_ASSEMBLED.search(_LITERAL_TEXT.sub(lambda m: m[0][:1], command)))


# A process's environment holds the keys `env` would print. The path is
# matched at the end of the word so that a relative spelling counts.
_PROCESS_ENVIRONMENT = re.compile(r"(?:^|/)proc/(?:[^/]+/)+environ$")
# A directory whose recursive search reaches one.
_PROCESS_DIRECTORY = re.compile(
    r"(?:^|/)proc(?:/(?:self|thread-self|\d+)(?:/task(?:/\d+)?)?)?/?$"
)
# A data file named for the secret it holds, or a private key, as a path or
# as the `<rev>:<path>` of a commit. `secrets.py` is code and stays approved.
_SECRET_FILE = re.compile(
    r"(?:^|[/:<=])(?:[\w.-]*[._-])?(?:secrets?\.(?:ya?ml|json|toml|ini|txt|enc|properties)"
    r"|[\w-]+\.(?:pem|key|p12|pfx|jks|keystore))$",
    re.IGNORECASE,
)


# The shell rewrites a command before it runs. Quotes and backslashes
# hide a name from the deny list (`cat .e''nv` runs `cat .env`), and a
# glob, brace or variable names a file the text never spells out
# (`cat .e?v`, `cat $F`). Readers and searchers with such an operand
# fall through to the dialog.
_EXPANDING = re.compile(r"[*?\[{$]")
_READERS = frozenset(
    {"cat", "head", "tail", "wc", "file", "stat", "realpath", "dirname", "basename"}
)


@dataclass(frozen=True)
class _SearchSyntax:
    """Which options of one search tool consume the next word.

    The same letter means different things to each tool: `grep -T` and
    `ag -t` take no value, while `rg -T` and `rg -t` do. Counting a flag
    as value-taking when it is not hides the real path behind it. A flag
    is listed only when the tool's own documentation says it requires a
    value.
    """

    value_flags: frozenset[str]
    # Options that supply the pattern, so no positional is the pattern:
    # `grep -e token FILE`, `grep -etoken FILE`, `grep --regexp=token FILE`.
    pattern_flags: frozenset[str]
    # Short value options that end a `-ie` style cluster.
    value_letters: frozenset[str]
    # Short pattern options. Inside a cluster the rest is the pattern.
    pattern_letters: frozenset[str]
    # Short options whose value counts only when it is a number. Any other
    # word, attached or not, is the search pattern instead.
    number_letters: frozenset[str] = frozenset()


# grep: the GNU grep manual and BSD grep(1). `-T` is --initial-tab, and
# --context is left out because both document only `--context=NUM`.
# rg: `rg --help`. ag: the getopt string in ag's src/options.c, where
# `-t` is --all-text, `-f` is --follow, `-g PATTERN` replaces the search
# pattern, and the long --after, --before and --context take a value
# only after `=`. ag's `-A`, `-B` and `-C` keep their value only when it
# parses as a number, and otherwise read it as the search pattern.
_SEARCH_SYNTAX = {
    "grep": _SearchSyntax(
        value_flags=frozenset(
            {
                "-e",
                "--regexp",
                "-f",
                "--file",
                "-m",
                "--max-count",
                "-A",
                "-B",
                "-C",
                "--include",
                "--exclude",
                "--exclude-dir",
            }
        ),
        pattern_flags=frozenset({"-e", "--regexp", "-f", "--file"}),
        value_letters=frozenset("mABC"),
        pattern_letters=frozenset("ef"),
    ),
    "rg": _SearchSyntax(
        value_flags=frozenset(
            {
                "-e",
                "--regexp",
                "-f",
                "--file",
                "-g",
                "--glob",
                "--iglob",
                "-t",
                "--type",
                "-T",
                "--type-not",
                "-m",
                "--max-count",
                "-A",
                "-B",
                "-C",
                "--context",
            }
        ),
        pattern_flags=frozenset({"-e", "--regexp", "-f", "--file"}),
        value_letters=frozenset("gtTmABC"),
        pattern_letters=frozenset("ef"),
    ),
    "ag": _SearchSyntax(
        value_flags=frozenset(
            {
                "-G",
                "--file-search-regex",
                "-g",
                "-m",
                "--max-count",
                "-p",
                "--path-to-ignore",
                "-W",
                "--width",
                "--depth",
                "--ignore",
            }
        ),
        pattern_flags=frozenset({"-g"}),
        value_letters=frozenset("GmpW"),
        pattern_letters=frozenset("g"),
        number_letters=frozenset("ABC"),
    ),
}
_SEARCHERS = frozenset(_SEARCH_SYNTAX)
# Modes that take no pattern at all: `rg --files PATH`.
_PATTERNLESS_MODES = frozenset({"--files", "--type-list"})


def _shell_words(command: str) -> list[str] | None:
    """Split *command* as the shell would, or None when it will not parse."""
    try:
        return shlex.split(command)
    except ValueError:
        return None


def _scan_cluster(cluster: str, syntax: _SearchSyntax) -> tuple[bool, bool, bool]:
    """Read a short option cluster such as `-ie` or `-ietoken`.

    Returns whether it supplies the pattern, whether the next word is its
    value, and whether the next word is its value only if it is a number.
    """
    for index, letter in enumerate(cluster):
        if letter in syntax.value_letters:
            break
        if letter in syntax.number_letters:
            attached = cluster[index + 1 :]
            if not attached:
                return False, False, True
            # `ag -Ctoken`: the whole word is the pattern.
            return not attached.isdigit(), False, False
        if letter in syntax.pattern_letters:
            return True, index == len(cluster) - 1, False
    return False, False, False


def _pattern_files(head: str, args: list[str]) -> list[str]:
    """Return the files a searcher reads its patterns or exclusions from."""
    found = []
    for index, word in enumerate(args):
        following = args[index + 1 : index + 2]
        name, separator, value = word.partition("=")
        if name in ("--file", "--exclude-from"):
            found += [value] if separator else following
        elif head != "ag" and word.startswith("-") and not word.startswith("--"):
            # `-f FILE`, `-fFILE` and `-rf FILE` carry it inside a cluster.
            _, given, attached = word[1:].partition("f")
            if given:
                found += [attached] if attached else following
    return found


def _path_operands(words: list[str]) -> list[str]:
    """Return the operands of a reader or searcher that name files."""
    # The safe patterns match case-insensitively, and macOS runs GIT as git.
    head, rest = words[0].lower(), words[1:]
    if head in _READERS:
        return [word for word in rest if not word.startswith("-")]
    # `git diff`, `git log` and `git show` take a glob pathspec, after `--` or not, and
    # `.env*` reaches the file the deny list names. Revisions are counted
    # too, so a reflog `HEAD@{1}` goes to the dialog as well.
    if head == "git" and rest and rest[0].lower() in ("diff", "log", "show"):
        return [word for word in rest[1:] if not word.startswith("-")]
    if head not in _SEARCHERS:
        return []
    syntax = _SEARCH_SYNTAX[head]
    positional: list[str] = []
    pattern_files = _pattern_files(head, rest)
    takes_value = False
    takes_number = False
    pattern_given = False
    for word in rest:
        if takes_value:
            takes_value = False
            continue
        if takes_number:
            takes_number = False
            if word.isdigit():
                continue
        if word in syntax.value_flags:
            takes_value = True
            pattern_given = pattern_given or word in syntax.pattern_flags
        elif word in _PATTERNLESS_MODES:
            pattern_given = True
        elif word.startswith("--"):
            # getopt accepts a prefix: `--reg=KEY` supplies the pattern.
            name = word.split("=", 1)[0]
            pattern_given = pattern_given or any(
                flag.startswith(name) for flag in syntax.pattern_flags
            )
        elif word.startswith("-"):
            supplies, takes_value, takes_number = _scan_cluster(word[1:], syntax)
            pattern_given = pattern_given or supplies
        else:
            positional.append(word)
    # Without a pattern option, the first positional is the pattern.
    return pattern_files + (positional if pattern_given else positional[1:])


def _file_named_by(word: str) -> str:
    """Return the path a word names, without a redirect or spare segments."""
    path = re.sub(r"^\d*<+", "", word)
    return _resolve_path(path) if path[:1] in "/~$" else posixpath.normpath(path)


def _reaches_a_secret(words: list[str]) -> bool:
    """Whether a command names a secret, or searches a directory holding one.

    Readers of a credential directory are denied outright. Any other
    command naming one (`ls ~/.aws`, `cp ~/.kube/config /tmp`) goes to the
    dialog, as do a process's environment and a file named as a secret.
    """
    operands = words[1:]
    if any(_names_credential_path(word) for word in operands):
        return True
    searching = words[0].lower() in _SEARCHERS
    # A search pattern such as `grep secrets.yml README.md` is not a file.
    files = _path_operands(words) if searching else operands
    if any(
        _PROCESS_ENVIRONMENT.search(path) or _SECRET_FILE.search(path)
        for path in map(_file_named_by, files)
    ):
        return True
    # A search of a directory above one reaches every token file below
    # it: grep with -r, rg and ag by default. Every word is checked rather
    # than the parsed operands, so a recursion flag cannot be missed.
    return searching and any(
        _holds_credential_directory(word)
        or _PROCESS_DIRECTORY.search(_file_named_by(word)) is not None
        for word in operands
    )


def check_safe(command: str) -> Decision | None:
    """Check if command matches safe patterns.

    Rejects commands containing shell chaining metacharacters
    (;, |, &&, ``, $(), newline) even if the prefix looks safe, to
    prevent auto-approving ``ls; dangerous_command``.

    Args:
        command: The command string to check.

    Returns:
        Decision to allow if safe, None otherwise.

    """
    # Trailing whitespace is not a chain, so it is removed before the test;
    # a newline anywhere else is treated as the separator it is.
    candidate = command.strip()

    # Commands with chaining, substitution or an output redirect (`>`
    # writes a file) never get auto-approved.
    if _CHAIN_CHARS.search(candidate):
        return None

    words = _shell_words(candidate)
    if not words or not _options_are_safe(words):
        return None
    # The echo pattern names each variable it allows.
    if (words[0] != "echo" and _shell_assembles_a_word(candidate)) or any(
        _EXPANDING.search(op) for op in _path_operands(words)
    ):
        return None
    if _reaches_a_secret(words):
        return None

    # Quotes hide a word from a pattern on the text: `find . '-delete'`
    # deletes. So the words the shell passes must be safe as well.
    passed = " ".join(words)
    for pattern in SAFE_PATTERNS:
        if re.match(pattern, candidate, re.IGNORECASE) and re.match(
            pattern, passed, re.IGNORECASE
        ):
            logger.debug("Safe pattern matched: %s", pattern)
            return Decision(PermissionDecision.ALLOW)
    return None


def evaluate_permission(tool_name: str, tool_input: dict[str, Any]) -> Decision | None:
    """Evaluate permission request and return decision.

    Args:
        tool_name: The Claude Code tool being invoked (e.g., "Bash").
        tool_input: The tool input parameters.

    Returns:
        Decision if determined, None to show dialog.

    """
    # Only process Bash commands for now
    if tool_name != "Bash":
        return None

    command = tool_input.get("command", "")
    if not command:
        return None

    # Dangerous patterns take priority, on the text and on what the shell
    # makes of it once quotes and backslashes are removed.
    dangerous = check_dangerous(command)
    if dangerous:
        return dangerous
    # `..` is resolved in a third pass: `~/.config/../.config/gh` is gh.
    words = _shell_words(command) or []
    for rewritten in (words, [_resolve_path(word) for word in words]):
        if rewritten and " ".join(rewritten) != command:
            dangerous = check_dangerous(" ".join(rewritten))
            if dangerous:
                return dangerous

    # Then check safe patterns
    safe = check_safe(command)
    if safe:
        return safe

    # Unknown - show dialog
    return None


def format_hook_output(decision: Decision | None) -> dict[str, Any]:
    """Format decision as hook-compatible output.

    Args:
        decision: The permission decision, or None for default behavior.

    Returns:
        Dictionary suitable for hook JSON output.

    """
    output: dict[str, Any] = {
        "hookSpecificOutput": {
            "hookEventName": "PermissionRequest",
        }
    }

    if decision:
        output["hookSpecificOutput"]["decision"] = decision.to_dict()

    return output


def main() -> int:
    """Execute hook entry point.

    Returns:
        Exit code (0 for success).

    """
    # Read hook input from stdin
    try:
        hook_input = json.load(sys.stdin)
    except json.JSONDecodeError as e:
        logger.warning("Failed to parse hook input as JSON: %s", e)
        # Return empty output to show default dialog
        print(json.dumps(format_hook_output(None)))
        return 0
    if not isinstance(hook_input, dict):
        hook_input = {}

    # Extract tool information
    tool_name = hook_input.get("tool_name", "")
    tool_input = hook_input.get("tool_input", {})

    # Evaluate permission
    decision = evaluate_permission(tool_name, tool_input)

    # Output result
    print(json.dumps(format_hook_output(decision)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
