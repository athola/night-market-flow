"""Graph parsing, communities and challenges, against what the docs promise."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from gauntlet import communities as communities_module
from gauntlet.communities import get_architecture_overview
from gauntlet.flows import trace_flows
from gauntlet.graph import GraphStore
from gauntlet.graph_challenges import generate_graph_challenges
from gauntlet.incremental import full_build
from gauntlet.models import ChallengeType
from gauntlet.progress import ProgressTracker
from gauntlet.scoring import evaluate_answer

pytest.importorskip("tree_sitter")

_PLUGIN = Path(__file__).parents[2]


def _script(name: str, *args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(_PLUGIN / "scripts" / name), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def _build(root: Path, source: dict[str, str]) -> GraphStore:
    for name, text in source.items():
        (root / name).write_text(text)
    graph = GraphStore(root / "graph.db")
    full_build(str(root), graph)
    return graph


def _calls(graph: GraphStore) -> set[tuple[str, str]]:
    rows = graph._conn.execute(
        "SELECT source_qn, target_qn FROM edges WHERE kind = 'CALLS'"
    )
    return {(a.rsplit("::", 1)[-1], b.rsplit("::", 1)[-1]) for a, b in rows}


def _names(graph: GraphStore) -> list[str]:
    return sorted(
        n.qualified_name.rsplit("::", 1)[-1]
        for n in graph.get_all_nodes()
        if "::" in n.qualified_name
    )


def test_go_methods_carry_their_receiver_type(tmp_path: Path) -> None:
    graph = _build(
        tmp_path,
        {
            "m.go": "package main\n"
            "type G struct{}\n"
            'func (g *G) Greet() string { return "a" }\n'
            "type H struct{}\n"
            'func (h H) Wave() string { return "b" }\n'
            "func main() {\n g := &G{}\n g.Greet()\n}\n"
        },
    )

    assert {"G.Greet", "H.Wave"} <= set(_names(graph))
    assert ("main", "G.Greet") in _calls(graph)
    graph.close()


def test_nested_classes_keep_their_outer_name(tmp_path: Path) -> None:
    body = "    class Meta:\n        def f(self):\n            pass\n"
    graph = _build(tmp_path, {"n.py": f"class O:\n{body}class P:\n{body}"})

    assert {"O.Meta", "O.Meta.f", "P.Meta", "P.Meta.f"} <= set(_names(graph))
    graph.close()


def _call_tree(callers: int) -> dict[str, str]:
    source = "def target():\n    pass\n\ndef other():\n    pass\n\n" + "".join(
        f"def c{i}():\n    target()\n    other()\n\n" for i in range(callers)
    )
    return {"use.py": source}


@pytest.mark.parametrize("callers", [1, 9])
def test_challenge_answers_list_every_affected_name(
    tmp_path: Path, callers: int
) -> None:
    graph = _build(tmp_path, _call_tree(callers))
    expected = sorted(f"c{i}" for i in range(callers))

    challenges = generate_graph_challenges(graph, count=2)

    assert len(challenges) == 2
    for challenge in challenges:
        assert challenge.answer == ", ".join(expected)
        assert evaluate_answer(challenge, ", ".join(expected)) == "pass"
    assert {c.type for c in challenges} == {
        ChallengeType.IMPACT_PREDICTION,
        ChallengeType.DEPENDENCY_TRACE,
    }
    graph.close()


_TWO_FILES = {
    "a.py": "def one():\n    two()\n\ndef two():\n    pass\n",
    "b.py": "def three():\n    pass\n",
}


def _community_count(db: Path) -> int:
    graph = GraphStore(db)
    try:
        return graph._conn.execute("SELECT COUNT(*) FROM communities").fetchone()[0]
    finally:
        graph.close()


def test_build_stores_communities_and_names_the_algorithm(tmp_path: Path) -> None:
    for name, text in _TWO_FILES.items():
        (tmp_path / name).write_text(text)

    result = _script("graph_build.py", str(tmp_path), cwd=tmp_path)

    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["community_algorithm"] in {"leiden", "file"}
    assert report["communities_stored"] > 0
    assert _community_count(tmp_path / ".gauntlet" / "graph.db") > 0


def test_missing_igraph_keeps_a_stored_leiden_result(tmp_path: Path) -> None:
    graph = _build(tmp_path, _TWO_FILES)
    graph.store_communities([{"name": "from-leiden", "node_qns": [], "cohesion": 1}])
    graph.set_metadata("community_algorithm", "leiden")

    with patch.object(
        communities_module, "_leiden_communities", side_effect=ImportError("igraph")
    ):
        overview = get_architecture_overview(graph)

    assert overview["algorithm"] == "file"
    assert overview["stored"] is False
    assert overview["stored_algorithm"] == "leiden"
    names = [r[0] for r in graph._conn.execute("SELECT name FROM communities")]
    assert names == ["from-leiden"]
    graph.close()


def test_fallback_result_is_stored_when_no_leiden_one_exists(tmp_path: Path) -> None:
    graph = _build(tmp_path, _TWO_FILES)

    with patch.object(
        communities_module, "_leiden_communities", side_effect=ImportError("igraph")
    ):
        overview = get_architecture_overview(graph)

    assert overview["algorithm"] == "file"
    assert overview["stored"] is True
    assert graph.get_metadata("community_algorithm") == "file"
    graph.close()


def test_impact_depth_is_honoured(tmp_path: Path) -> None:
    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    (tmp_path / "leaf.py").write_text("def leaf():\n    return 1\n")
    previous = "leaf"
    for name in ("mid", "upper", "top"):
        (tmp_path / f"{name}.py").write_text(
            f"def {name}():\n    return {previous}()\n"
        )
        previous = name
    git("init", "-q")
    git("add", "leaf.py", "mid.py", "upper.py", "top.py")
    git("-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-qm", "b")
    assert _script("graph_build.py", str(tmp_path), cwd=tmp_path).returncode == 0
    (tmp_path / "leaf.py").write_text("def leaf():\n    return 2\n")

    def affected(depth: str) -> int:
        result = _script(
            "graph_query.py", "--action", "impact", "--depth", depth, cwd=tmp_path
        )
        return json.loads(result.stdout)["total_affected"]

    assert affected("1") < affected("3")


def _ignored(repo: Path, path: str) -> bool:
    return (
        subprocess.run(
            ["git", "check-ignore", "-q", path], cwd=repo, check=False
        ).returncode
        == 0
    )


def test_developer_emails_are_never_committable(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    tracker = ProgressTracker(tmp_path / ".gauntlet")

    tracker.save(tracker.get_or_create("dev@example.com"))

    assert _ignored(tmp_path, ".gauntlet/progress/dev_example.com.json")


def test_build_ignores_state_and_progress(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "a.py").write_text("def a():\n    pass\n")

    assert _script("graph_build.py", str(tmp_path), cwd=tmp_path).returncode == 0

    for path in ("state/pass_token.json", "state/pending_challenge.json", "progress/x"):
        assert _ignored(tmp_path, f".gauntlet/{path}")


def test_gate_state_is_never_committable(tmp_path: Path) -> None:
    sys.path.insert(0, str(_PLUGIN / "hooks"))
    from precommit_gate import write_pass_token  # noqa: PLC0415 - hooks/ import

    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)

    write_pass_token(tmp_path / ".gauntlet", "abc")

    assert _ignored(tmp_path, ".gauntlet/state/pass_token.json")


def test_queries_return_what_the_diagram_skills_draw(tmp_path: Path) -> None:
    graph = _build(tmp_path, _TWO_FILES)

    [flow] = [f for f in trace_flows(graph) if f["entry_point"].endswith("::one")]
    overview = get_architecture_overview(graph)

    assert [(a[-3:], b[-3:]) for a, b in flow["edges"]] == [("one", "two")]
    assert set(flow["criticality_factors"]) == {
        "file_spread",
        "security",
        "external_calls",
        "test_gap",
        "depth",
    }
    assert any(
        qn.endswith("::one") for c in overview["communities"] for qn in c["members"]
    )
    assert overview["coupling"] == [] or "edges" in overview["coupling"][0]
    graph.close()


def test_missing_igraph_keeps_communities_of_unknown_origin(tmp_path: Path) -> None:
    graph = _build(tmp_path, _TWO_FILES)
    graph.store_communities([{"name": "unmarked", "node_qns": [], "cohesion": 1}])

    with patch.object(
        communities_module, "_leiden_communities", side_effect=ImportError("igraph")
    ):
        overview = get_architecture_overview(graph)

    assert overview["stored"] is False
    assert overview["stored_algorithm"] == "unknown"
    names = [r[0] for r in graph._conn.execute("SELECT name FROM communities")]
    assert names == ["unmarked"]
    graph.close()
