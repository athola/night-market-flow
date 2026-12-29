"""A prompt that names a paper tells the session how to read it."""

from __future__ import annotations

import io
import json
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from hooks.paper_link import advice, main

HOOK = Path(__file__).resolve().parents[2] / "hooks" / "paper_link.py"


@pytest.mark.parametrize(
    ("prompt", "name"),
    [
        ("read https://arxiv.org/abs/2609.36043 please", "2609.36043"),
        ("(see https://arxiv.org/pdf/2609.36043v2.pdf).", "2609.36043v2"),
        ("what does arXiv:2609.36043 say?", "2609.36043"),
        ("https://huggingface.co/papers/2610.21791 and gear", "2610.21791"),
        ("summarize the paper 2610.09239", "2610.09239"),
        ("https://doi.org/10.1145/3570361.3613268", "10.1145/3570361.3613268"),
        ("https://pmc.ncbi.nlm.nih.gov/articles/PMC7096066/", "PMC7096066"),
    ],
)
def test_a_named_paper_gets_the_command(prompt: str, name: str) -> None:
    text = advice(prompt)

    assert text is not None
    assert f"tome.channels.fetch paper {name}" in text
    assert "Do not ask the user" in text


@pytest.mark.parametrize(
    "prompt",
    [
        "",
        "fix the bug in arxiv.py",
        "the invoice was 2610.09239 dollars",
        "look at https://github.com/rsi-gear/gear",
        "<pasted_content id=1>\nsee arXiv:2609.36043\n</pasted_content id=1>",
    ],
)
def test_other_prompts_are_left_alone(prompt: str) -> None:
    assert advice(prompt) is None


def test_a_pasted_reference_list_is_not_a_request() -> None:
    assert advice(" ".join(f"arXiv:2610.{n:05}" for n in range(11))) is None


def test_two_papers_are_read_in_one_command() -> None:
    text = advice("compare arXiv:2609.36043 with https://arxiv.org/abs/2610.09239")

    assert text is not None and "paper 2609.36043 2610.09239" in text


def test_a_name_cannot_add_to_the_command() -> None:
    text = advice("https://doi.org/10.1145/x;$(touch${IFS}a)b")

    assert text is not None
    command = text.split("`")[1]
    assert shlex.split(command)[-1] == "10.1145/x;$(touch${IFS}a)b"


def test_the_hook_runs_as_claude_code_runs_it() -> None:
    done = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps({"prompt": "read arXiv:2609.36043"}),
        capture_output=True,
        text=True,
        check=True,
    )

    out = json.loads(done.stdout)["hookSpecificOutput"]
    assert out["hookEventName"] == "UserPromptSubmit"
    assert "2609.36043" in out["additionalContext"]


@pytest.mark.parametrize("stdin", ["", "not json", "[]", '{"prompt": null}'])
def test_input_it_cannot_use_is_ignored(
    stdin: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))

    main()

    assert capsys.readouterr().out == ""
