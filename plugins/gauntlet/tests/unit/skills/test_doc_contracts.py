"""Skills and the README against the code they describe."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from gauntlet.knowledge_store import KnowledgeStore
from gauntlet.ml import scorer
from gauntlet.models import BankProblem, ChallengeType, KnowledgeEntry

_PLUGIN = Path(__file__).parents[3]


def _read(relative: str) -> str:
    return (_PLUGIN / relative).read_text()


def _script(name: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(_PLUGIN / "scripts" / name), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_problem_bank_schema_loads_and_names_real_types() -> None:
    text = _read("skills/problem-bank/SKILL.md")
    block = text.split("## Problem Schema", 1)[1].split("```yaml\n", 1)[1]
    block = block.split("```", 1)[0]
    [proposal] = yaml.safe_load(block)
    required = text.split("Required fields:", 1)[1].split("Optional", 1)[0]
    types = re.search(r"challenge_type:.*?#(.*(?:\n\s*#.*)*)", block).group(1)

    BankProblem.from_dict({k: proposal[k] for k in re.findall(r"`(\w+)`", required)})
    for name in re.findall(r"\w+", types):
        ChallengeType(name)


def test_readme_names_existing_scorers() -> None:
    for name in re.findall(r"\b(\w+Scorer)\b", _read("README.md")):
        assert hasattr(scorer, name), name
    assert "raises the target difficulty" not in " ".join(_read("README.md").split())


def _entry(name: str, category: str, difficulty: int) -> KnowledgeEntry:
    return KnowledgeEntry(
        id=name,
        category=category,
        module="m",
        concept=name,
        detail=f"detail of {name}",
        difficulty=difficulty,
        extracted_at="",
        source="code",
    )


def test_onboarding_stage_can_be_drawn(tmp_path: Path) -> None:
    KnowledgeStore(tmp_path).save(
        [
            _entry("wanted", "architecture", 2),
            _entry("too-hard", "architecture", 4),
            _entry("other", "business_logic", 2),
        ]
    )

    for _ in range(3):
        result = _script(
            "challenge_engine.py",
            str(tmp_path),
            "--categories",
            "architecture",
            "data_flow",
            "--min-level",
            "1",
            "--max-level",
            "2",
        )
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["knowledge_entry_id"] == "wanted"


def test_onboarding_stages_stay_on_the_difficulty_scale() -> None:
    table = _read("skills/onboard/SKILL.md").split("## Stages", 1)[1].split("##", 1)[0]
    levels = re.findall(r"^\| \d \|.*\| ([\d-]+) \|$", table, re.MULTILINE)

    assert len(levels) == 5
    assert all(1 <= int(n) <= 4 for cell in levels for n in re.findall(r"\d", cell))


@pytest.mark.parametrize("challenge_type", ["impact_prediction", "nonsense"])
def test_engine_rejects_a_type_it_cannot_generate(
    tmp_path: Path, challenge_type: str
) -> None:
    KnowledgeStore(tmp_path).save([_entry("e", "architecture", 1)])

    result = _script("challenge_engine.py", str(tmp_path), "--type", challenge_type)

    assert result.returncode == 2
    assert "invalid choice" in result.stderr


def test_curation_report_names_only_flags_that_exist(tmp_path: Path) -> None:
    report = tmp_path / "report.md"
    assert _script("curate_problems.py", "--output", str(report)).returncode == 0
    usage = _script("curate_problems.py", "--help").stdout

    for flag in re.findall(r"curate_problems\.py (--[\w-]+)", report.read_text()):
        assert flag in usage, flag
    assert "--verbose" not in usage


def test_graph_build_skill_names_real_output_keys(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("def a():\n    pass\n")
    report = json.loads(_script("graph_build.py", str(tmp_path)).stdout)
    text = _read("skills/graph-build/SKILL.md")
    criterion = text.split("`nodes_created`", 1)[1].split("values", 1)[0]

    for key in ["nodes_created", *re.findall(r"`(\w+)`", criterion)]:
        assert key in report, key
