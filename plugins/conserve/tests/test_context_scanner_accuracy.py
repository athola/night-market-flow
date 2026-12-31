"""What the context scanner and duplicate detector report about real layouts."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import context_scanner as cs  # noqa: E402 - sys.path extended above to reach scripts/
import detect_duplicates as dd  # noqa: E402 - sys.path extended above


def _write(root: Path, name: str, text: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


class TestScannerReportsWhatTheSourceSays:
    """Detection follows the layouts projects really use."""

    def test_env_var_has_a_default_only_when_one_is_passed(
        self, tmp_path: Path
    ) -> None:
        """A variable without a default is one the reader has to set."""
        _write(
            tmp_path,
            "app.py",
            'import os\nA = os.getenv("NEEDED")\nB = os.environ.get("ALSO")\n'
            'C = os.getenv("OPT", "d")\nD = os.environ.get(\n    "WRAPPED", None\n)\n'
            'E = os.environ["HARD"]\n',
        )
        found = {v.name: v.has_default for v in cs.scan_directory(tmp_path).env_vars}
        assert found == {
            "NEEDED": False,
            "ALSO": False,
            "OPT": True,
            "WRAPPED": True,
            "HARD": False,
        }

    def test_multi_line_dependency_groups_are_read(self, tmp_path: Path) -> None:
        """Extras, markers and comments all hold characters that end a naive match."""
        _write(
            tmp_path,
            "pyproject.toml",
            '[project]\nname = "x"\ndependencies = [\n  "fastapi[all]>=0.1"]\n'
            "\n[project.optional-dependencies]\n"
            'dev = [\n    "pytest>=8",  # runner\n'
            "    \"tomli; python_version < '3.11'\",\n]\n"
            'docs = ["mkdocs"]\n'
            "\n[tool.poetry.group.test.dependencies]\n"
            'hypothesis = "^6"\n',
        )
        deps = {
            d.name: d.category
            for eco in cs.scan_directory(tmp_path).ecosystems
            for d in eco.dependencies
        }
        assert deps == {
            "fastapi": "runtime",
            "pytest": "dev",
            "tomli": "dev",
            "mkdocs": "runtime",
            "hypothesis": "dev",
        }

    def test_multi_line_and_reexport_imports_are_edges(self, tmp_path: Path) -> None:
        """Formatters wrap long imports, so one statement can span several lines."""
        _write(tmp_path, "web/util.ts", "export const a = 1\n")
        _write(tmp_path, "web/one.ts", 'import {\n  a,\n} from "./util"\n')
        _write(tmp_path, "web/two.ts", 'import type {\n  a,\n} from "./util";\n')
        _write(tmp_path, "web/three.ts", 'export {\n  a,\n} from "./util"\n')
        graph = cs.build_import_graph(tmp_path)
        assert graph.imported_by["web/util.ts"] == {
            "web/one.ts",
            "web/two.ts",
            "web/three.ts",
        }

    def test_top_level_test_and_tool_directories_are_skipped(
        self, tmp_path: Path
    ) -> None:
        """A route in a test helper is not part of the application."""
        _write(tmp_path, "tests/helpers.py", '@app.get("/fake")\ndef f(): ...\n')
        _write(tmp_path, "scripts/tool.py", "token = authenticate()\n")
        _write(tmp_path, "hooks/h.py", "token = authenticate()\n")
        result = cs.scan_directory(tmp_path)
        assert result.routes == []
        assert result.middleware == []

    def test_a_model_with_other_annotation_types_is_listed(
        self, tmp_path: Path
    ) -> None:
        """Fields count by position in the class body, whatever their type."""
        _write(
            tmp_path,
            "models.py",
            "class Event(BaseModel):\n"
            '    """Docs.\n\n    note: not a field\n    """\n\n'
            "    at: datetime\n    who: UUID | None = None\n    meta: dict = {\n"
            '        "k": 1,\n    }\n    model_config = {}\n\n'
            "    def f(self):\n        local: int = 1\n",
        )
        schemas = cs.scan_directory(tmp_path).schemas
        assert [(s.name, s.field_count) for s in schemas] == [("Event", 3)]

    def test_framework_without_locations_prints_no_parentheses(
        self, tmp_path: Path
    ) -> None:
        """A framework known only from requirements has no file to point at."""
        _write(tmp_path, "requirements.txt", "fastapi\n")
        from context_scanner.renderers import render_section  # noqa: PLC0415 - local

        text = render_section(cs.scan_directory(tmp_path), "frameworks")
        assert "FastAPI" in text
        assert "()" not in text


class TestScannerStateStaysHonest:
    """Its own output is not scanned, and a changed tree is rescanned."""

    def test_second_scan_does_not_count_the_first(self, tmp_path: Path) -> None:
        """The scanner writes its cache and wiki into the tree it scans."""
        _write(tmp_path, "src/app.py", "x = 1\n")
        _write(tmp_path, ".codesight/routes.md", "# Routes\n")
        assert cs.main([str(tmp_path), "--no-cache"]) == 0
        cache = tmp_path / ".codesight-cache.json"
        assert cache.is_file()
        second = cs.scan_directory(tmp_path)
        assert second.total_files == 1
        assert [d.path for d in second.directories] == ["src"]

    @pytest.mark.parametrize(
        "change",
        [
            lambda root: _write(root, ".env.example", "NEWVAR=1\n"),
            lambda root: (root / "src/app.py").rename(root / "src/zz.py"),
        ],
        ids=["new dotfile", "rename"],
    )
    def test_fingerprint_changes_with_the_tree(self, tmp_path: Path, change) -> None:
        """An unchanged fingerprint serves the stale cached scan."""
        _write(tmp_path, "src/app.py", "x = 1\n")
        before = cs.compute_fingerprint(tmp_path)
        change(tmp_path)
        assert cs.compute_fingerprint(tmp_path) != before


class TestBlastTarget:
    """A blast radius is only reported for a file that was found."""

    @pytest.fixture
    def project(self, tmp_path: Path) -> Path:
        """Two modules where `user` imports `core`."""
        _write(tmp_path, "src/core.py", "x = 1\n")
        _write(tmp_path, "src/user.py", "import core\n")
        return tmp_path

    @pytest.mark.parametrize("spelling", ["src/core.py", "./src/core.py", "ABSOLUTE"])
    def test_any_spelling_of_the_path_finds_dependents(
        self, project: Path, spelling: str, capsys
    ) -> None:
        """The graph keys are relative, and people paste paths in any form."""
        if spelling == "ABSOLUTE":
            spelling = str(project / "src/core.py")
        assert cs.main(["--blast", spelling, str(project)]) == 0
        assert "Direct dependents: 1" in capsys.readouterr().out

    @pytest.mark.parametrize("target", ["src/nope.py", "/etc/hostname", "src"])
    def test_a_target_that_is_not_a_source_file_is_an_error(
        self, project: Path, target: str, capsys
    ) -> None:
        """For a typo, "no dependents" reads as permission to delete."""
        assert cs.main(["--blast", target, str(project)]) == 1
        captured = capsys.readouterr()
        assert "No dependents found" not in captured.out
        assert target in captured.err


class TestDuplicates:
    """Only code repeated in two places is a duplicate."""

    @pytest.mark.parametrize("second", ["pears", "it's pears"])
    def test_different_comment_blocks_are_not_duplicates(
        self, tmp_path: Path, second: str
    ) -> None:
        """Comment lines normalize to nothing, which made all of them equal."""
        _write(tmp_path, "a.py", "".join(f"# about apples {i}\n" for i in range(6)))
        _write(tmp_path, "b.py", "".join(f"# {second} {i}\n" for i in range(6)))
        assert dd.find_duplicates([tmp_path]).duplicates == []

    def test_a_dropped_group_does_not_hide_a_later_one(self, tmp_path: Path) -> None:
        """Lines count as seen only once their group is reported."""
        calls = "".join(f"call_{i}()\n" for i in range(5))
        _write(tmp_path, "a.py", "x = 1\n" * 6 + calls)
        _write(tmp_path, "b.py", "x = 1\n" * 3 + calls)
        found = dd.find_duplicates([tmp_path]).duplicates
        starts = {
            (Path(name).name, start)
            for block in found
            for name, start, _end in block.locations
        }
        # `x = 1` three times then two calls: a.py line 4 and b.py line 1.
        assert {("a.py", 4), ("b.py", 1)} <= starts


def test_duplicates_are_found_in_a_project_under_a_folder_named_build(
    tmp_path: Path,
) -> None:
    """Skip names apply to what is inside the given folder, not above it."""
    project = tmp_path / "build" / "project"
    (project / "node_modules").mkdir(parents=True)
    (project / "a.py").write_text("x = 1\n")
    (project / "node_modules" / "b.py").write_text("x = 1\n")

    found = dd._collect_files([project], {".py"})

    assert found == [project / "a.py"]
