"""Shell blocks in scribe's skills run and print what the text says."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

SKILLS = Path(__file__).resolve().parents[3] / "skills"


def _blocks(relative: str) -> list[str]:
    return re.findall(r"```bash\n(.*?)```", (SKILLS / relative).read_text(), re.S)


def _bash(script: str, cwd: Path) -> str:
    run = subprocess.run(
        ["bash", "-c", script], cwd=cwd, capture_output=True, text=True, check=False
    )
    assert run.returncode == 0, run.stderr
    return run.stdout


@pytest.mark.unit
def test_the_sample_intake_block_copies_the_samples(tmp_path: Path) -> None:
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "a.md").write_text("a sample\n")
    block = _blocks("voice-extract-playbook/modules/sample-intake.md")[0]

    _bash(f'HOME="{tmp_path}"; set -- me "{tmp_path}/in"\n{block}', tmp_path)

    copied = tmp_path / ".claude" / "voice-profiles" / "me" / "samples"
    assert (copied / "sample-01.md").read_text() == "a sample\n"


@pytest.mark.unit
@pytest.mark.skipif(shutil.which("rg") is None, reason="ripgrep not installed")
def test_a_documented_and_read_variable_is_not_a_phantom(tmp_path: Path) -> None:
    for folder in ("docs", "src"):
        (tmp_path / folder).mkdir()
    (tmp_path / "docs" / "a.md").write_text("Set `API_KEY`, `RUST_LOG` and `GONE`.\n")
    (tmp_path / "README.md").write_text("Also `API_KEY`.\n")
    (tmp_path / "src" / "a.py").write_text('os.environ["API_KEY"]\n')
    (tmp_path / "src" / "a.rs").write_text('env::var("RUST_LOG")\n')
    block = next(
        b
        for b in _blocks("slop-detector/modules/hallucination-detection.md")
        if "code-keys" in b
    )

    assert _bash(block, tmp_path).split() == ["GONE"]


@pytest.mark.unit
def test_header_depth_counts_hashes(tmp_path: Path) -> None:
    (tmp_path / "file.md").write_text("## Title\n")
    block = next(
        b
        for b in _blocks("style-learner/modules/feature-extraction.md")
        if "Header depth" in b
    )
    command = block.split("# Header depth\n", 1)[1]

    assert _bash(command, tmp_path).strip() == "2"
