"""Values the tracker refuses, and the commands the docs tell a reader to run."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

import pytest

from minister.project_tracker import ProjectTracker, build_cli_parser

PLUGIN = Path(__file__).parents[2]

ADD = (
    "add --id a --title t --initiative i --phase Planning/Ongoing "
    "--priority High --owner o"
).split()


@pytest.mark.parametrize(
    "argv",
    [
        [*ADD, "--effort", "-5", "--due", "2026-01-01"],
        [*ADD, "--effort", "nan", "--due", "2026-01-01"],
        [*ADD, "--effort", "1", "--due", "banana"],
        ["update", "--id", "a", "--completion", "500"],
        ["update", "--id", "a", "--completion", "-1"],
    ],
)
def test_impossible_value_is_a_usage_error(argv: list[str]) -> None:
    """Bad input stops at the parser, before the tracker file is written."""
    with pytest.raises(SystemExit) as error:
        build_cli_parser().parse_args(argv)
    assert error.value.code == 2


def test_export_creates_the_directory_it_writes_into(tmp_path: Path) -> None:
    """The documented path does not exist in a fresh checkout."""
    target = tmp_path / "docs" / "artifacts" / "demo.csv"

    ProjectTracker(data_file=tmp_path / "data.json").export_csv(target)

    assert target.read_text().startswith("id,title")


def _documented_tracker_calls() -> list[tuple[str, str]]:
    calls = []
    for path in sorted(PLUGIN.rglob("*.md")):
        if ".venv" in path.parts:
            continue
        text = path.read_text().replace("\\\n", " ")
        for match in re.finditer(r"tracker\.py ([a-z-][^`\n>|]*)", text):
            calls.append((str(path.relative_to(PLUGIN)), match.group(1).strip()))
    return calls


def test_documented_tracker_calls_parse() -> None:
    """Feeds every call in the docs to the real parser."""
    # A lone subcommand is a mention in prose, not a command to run.
    calls = [
        (where, call)
        for where, call in _documented_tracker_calls()
        if call.split()[0] in SUBCOMMANDS and len(call.split()) > 1
    ]
    assert len(calls) >= 8, calls
    rejected = []
    for where, call in calls:
        try:
            build_cli_parser().parse_args(shlex.split(call, comments=True))
        except SystemExit:
            rejected.append(f"{where}: {call}")
    assert rejected == []


SUBCOMMANDS = {"add", "update", "status", "export"}
