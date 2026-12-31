"""Rust heuristics, SARIF, the PR hook and Tier 1 on inputs they once misread."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from pensive.reporting.formatters import SarifFormatter
from pensive.skills.rust_review import RustReviewSkill
from pensive.skills.tiered_audit import FIX_KEYWORDS

_PLUGIN = Path(__file__).parents[2]
sys.path.insert(0, str(_PLUGIN / "hooks"))
sys.path.insert(0, str(_PLUGIN / "scripts"))

import pr_blast_radius  # noqa: E402 - needs hooks/ on the path
import tiered_audit  # noqa: E402 - needs scripts/ on the path


@pytest.fixture
def analyze(mock_skill_context):
    def run(method: str, source: str, *args: str) -> dict:
        mock_skill_context.get_file_content.return_value = source
        return getattr(RustReviewSkill(), method)(mock_skill_context, *args)

    return run


def _lines(findings: list[dict]) -> list[int]:
    return [finding["line"] for finding in findings]


def test_a_lone_mutable_borrow_is_not_mixed(analyze) -> None:
    result = analyze("analyze_ownership", "f(&mut a);\nf(&mut a, &a);\n", "x.rs")

    assert _lines(result["borrow_checker_issues"]) == [2]


def test_assigning_a_literal_moves_nothing(analyze) -> None:
    source = "let a = false;\nlet n = 5;\nif b == false && m == 5 {}\n"

    result = analyze("analyze_ownership", source, "x.rs")

    assert result["violations"] == []


def test_any_unawaited_async_function_is_reported(analyze) -> None:
    source = (
        "async fn load_user() -> u8 { 1 }\n"
        "async fn handler() {\n"
        "    let x = load_user();\n"
        "    drop(x);\n"
        "}\n"
        "async fn joined() {\n"
        "    join!(load_user(), load_user());\n"
        "}\n"
        "async fn awaited() {\n"
        "    let y = load_user().await;\n"
        "}\n"
    )

    result = analyze("analyze_async_patterns", source, "x.rs")

    assert _lines(result["missing_awaits"]) == [3]


@pytest.mark.parametrize("placeholder", ["{}", "{id}", "{0}", "{:?}", "{{{id}}}"])
def test_sql_built_with_any_placeholder_is_flagged(analyze, placeholder) -> None:
    # Rust source for the analyzer to read, never a query.
    source = 'let q = format!("SELECT * FROM t WHERE id = @");\n'.replace(  # nosec B608
        "@", placeholder
    )

    result = analyze("analyze_sql_injection", source, "x.rs")

    assert _lines(result["sql_injection_risks"]) == [1]


def test_escaped_braces_are_not_a_placeholder(analyze) -> None:
    source = 'let q = format!("SELECT {{}} FROM t");\n'

    result = analyze("analyze_sql_injection", source, "x.rs")

    assert result["sql_injection_risks"] == []


def test_every_dependency_form_is_listed(analyze) -> None:
    manifest = (
        "[dependencies]\n"
        'serde = "1"\n'
        'serde-json = "1"\n'
        'openssl-sys = { version = "0.9", features = ["vendored"] }\n'
        'local = { path = "../local" }\n'
        "[dev-dependencies]\n"
        'tokio-test = "0.4"\n'
        "[dependencies.tokio]\n"
        'version = "=1.0"\n'
        'features = ["full"]\n'
        "[features]\n"
        "default = []\n"
    )

    result = analyze("analyze_dependencies", manifest)

    assert {d["name"]: d["version"] for d in result["dependencies"]} == {
        "serde": "1",
        "serde-json": "1",
        "openssl-sys": "0.9",
        "local": "",
        "tokio-test": "0.4",
        "tokio": "=1.0",
    }
    assert [i["dependency"] for i in result["version_issues"]] == ["tokio", "tokio"]


def test_the_word_lifetime_in_a_comment_is_no_annotation(analyze) -> None:
    result = analyze("analyze_memory_safety", "// lifetime of the cache\n", "x.rs")

    assert result["lifetime_issues"] == []


def test_a_return_after_a_macro_is_not_part_of_it(analyze) -> None:
    source = (
        "macro_rules! one { () => { 1 } }\n"
        "fn f() -> u8 {\n"
        "    return one!();\n"
        "}\n"
        "macro_rules! bail {\n"
        "    () => {\n"
        "        return 0\n"
        "    };\n"
        "}\n"
    )

    result = analyze("analyze_macros", source, "x.rs")

    assert _lines(result["problematic_patterns"]) == [7]


def test_a_default_method_does_not_end_its_trait(analyze) -> None:
    source = (
        "trait T {\n"
        "    fn a(&self) {\n"
        "    }\n"
        "    fn make<U>(&self);\n"
        "}\n"
        "fn free<V>() {}\n"
    )

    result = analyze("analyze_traits", source, "x.rs")

    assert _lines(result["object_safety_issues"]) == [4]


def test_sarif_regions_start_at_line_one() -> None:
    report = SarifFormatter().format(
        [{"id": "PYSX", "file": "a.py", "line": 0, "severity": "low"}]
    )
    parsed = json.loads(report) if isinstance(report, str) else report

    region = parsed["runs"][0]["results"][0]["locations"][0]["physicalLocation"]
    assert region["region"]["startLine"] == 1


@pytest.mark.parametrize(
    ("command", "base"),
    [
        ("git checkout -Bwip && gh pr create --fill", None),
        ("cat <<'EOF' > n\nit isn't\nEOF\ngh pr create --base dev", "dev"),
        ('gh pr create --body "$(cat <<\'EOF\'\nsay "hi\nEOF\n)" -B main', "main"),
        ("gh pr create --fill && git checkout -B other", None),
        ("gh pr create -Bmain", "main"),
    ],
)
def test_the_base_branch_comes_from_the_pr_command_alone(command, base) -> None:
    assert pr_blast_radius._explicit_base(command) == base


@pytest.mark.parametrize(
    "message",
    ["fix: x", "fixes crash", "fixed the parser", "reverts abc", "patched", "hotfixes"],
)
def test_fix_commits_are_recognized_in_every_form(message: str) -> None:
    assert FIX_KEYWORDS.search(message)


def test_words_containing_fix_are_not_fix_commits() -> None:
    assert FIX_KEYWORDS.search("add a prefix fixture") is None


def test_tier1_reads_the_same_paths_under_any_git_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    repo = tmp_path / "repo"
    (repo / "pkg").mkdir(parents=True)

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)

    git("init", "-q")
    git("config", "user.email", "t@example.invalid")
    git("config", "user.name", "t")
    git("commit", "-q", "--allow-empty", "-m", "base")
    git("tag", "base")
    for i in range(5):
        (repo / "pkg" / f"é{i}.py").write_text("x = 1\n")
    git("add", ".")
    git("commit", "-qm", "add")
    git("config", "diff.relative", "true")
    git("config", "color.ui", "always")

    results, _ = tiered_audit.collect("base", repo / "pkg")

    [flag] = results.new_cluster_flags
    assert "5" in flag.detail
