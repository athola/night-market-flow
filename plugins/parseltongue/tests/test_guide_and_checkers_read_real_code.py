"""The guide, race detector and version checker on ordinary Python."""

from __future__ import annotations

import pytest

from parseltongue.analysis.async_analysis.race_conditions import (
    detect_race_conditions,
)
from parseltongue.analysis.compatibility_checker import CompatibilityChecker
from parseltongue.analysis.testing_guide import TestingGuideSkill as GuideSkill


@pytest.mark.parametrize(
    ("code", "key"),
    [
        (
            "import pytest\n@pytest.mark.parametrize('v', [1])\ndef test_a(v): pass\n",
            "uses_parametrize",
        ),
        ("import pytest\n@pytest.fixture\ndef c(): return 1\n", "uses_fixtures"),
        ("import pytest\n@pytest.fixture()\ndef c(): return 1\n", "uses_fixtures"),
        ("def test_get(client): pass\n", "uses_fixtures"),
    ],
)
def test_pytest_idioms_are_recognized(code: str, key: str) -> None:
    info = GuideSkill()._analyze_test_file(code)

    assert info[key] is True


def test_self_is_not_a_fixture() -> None:
    info = GuideSkill()._analyze_test_file("class TestA:\n    def test_a(self): pass\n")

    assert info["uses_fixtures"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "code",
    [
        "from enum import Enum\nclass Color(Enum):\n    RED = 1\n",
        "class Config:\n    retries = 3\n\n    async def get(self):\n"
        "        return self.retries\n",
        "import asyncio\nclass C:\n    n = 0\n    def __init__(self):\n"
        "        self._lock = asyncio.Lock()\n    async def add(self):\n"
        "        async with self._lock:\n            self.n += 1\n",
    ],
)
async def test_classes_without_a_race_are_not_reported(code: str) -> None:
    result = await detect_race_conditions(code)

    assert result["race_conditions"]["unsynchronized_shared_state"] == {}
    assert result["race_conditions"]["recommendations"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "mutation", ["self.n += 1", "C.n = 2", "self.items.append(1)", "cls.items[0] = 1"]
)
async def test_an_unlocked_async_mutation_is_reported(mutation: str) -> None:
    code = (
        "class C:\n    n = 0\n    items = []\n\n"
        f"    async def change(self):\n        {mutation}\n"
    )

    result = await detect_race_conditions(code)

    assert "C" in result["race_conditions"]["unsynchronized_shared_state"]


@pytest.mark.parametrize(
    "code",
    [
        "def f(x: list[int]): pass\n",
        "def f() -> dict[str, int]: pass\n",
        "Alias = list[int]\n",
        "from __future__ import annotations\nAlias = dict[str, int]\n",
        "'a'.removeprefix('a')\n",
        "'a'.removesuffix('a')\n",
    ],
)
def test_python_3_9_features_exclude_3_8(code: str) -> None:
    report = CompatibilityChecker().check_compatibility(code, ["3.8", "3.9"])

    assert report["compatible_versions"] == ["3.9"]


def test_a_postponed_generic_annotation_runs_on_3_8() -> None:
    report = CompatibilityChecker().check_compatibility(
        "from __future__ import annotations\ndef f(x: list[int]): pass\n", ["3.8"]
    )

    assert report["compatible_versions"] == ["3.8"]
