"""Graph-aware challenge generation from code knowledge graph."""

from __future__ import annotations

import random
import uuid

from gauntlet.graph import GraphStore, bare_name
from gauntlet.models import (
    Challenge,
    ChallengeType,
    EdgeKind,
    GraphNode,
    NodeKind,
)


def _make_id() -> str:
    return "gch-" + uuid.uuid4().hex[:12]


def generate_graph_challenges(
    graph: GraphStore,
    count: int = 5,
) -> list[Challenge]:
    """Generate challenges from graph structural relationships.

    Produces two types:
    - IMPACT_PREDICTION: "What is affected if you change X?"
    - DEPENDENCY_TRACE: "What does X depend on / what depends on X?"
    """
    all_nodes = graph.get_all_nodes()
    # Filter to interesting nodes (functions and classes, not files)
    candidates = [
        n
        for n in all_nodes
        if n.kind in (NodeKind.FUNCTION, NodeKind.CLASS, NodeKind.TEST)
    ]

    if not candidates:
        return []

    # Shuffle and pick up to count * 2 candidates (we'll generate from best)
    random.shuffle(candidates)
    challenges: list[Challenge] = []

    for node in candidates:
        if len(challenges) >= count:
            break

        # Both question types ask who depends on the node.
        callers = _dependents(node, graph, depth=1)
        if not callers:
            continue

        if len(challenges) % 2 == 0:
            challenges.append(_impact_prediction(node, graph))
        else:
            challenges.append(_dependency_trace(node, callers))

    return challenges


_DEPENDENCY_EDGES = (EdgeKind.CALLS, EdgeKind.INHERITS, EdgeKind.IMPLEMENTS)


def _dependents(node: GraphNode, graph: GraphStore, depth: int) -> list[str]:
    """Names of the definitions that reach *node* within *depth* edges."""
    seen = {node.qualified_name}
    frontier = [node.qualified_name]
    names: set[str] = set()
    for _ in range(depth):
        reached: list[str] = []
        for target in frontier:
            for edge in graph.get_edges_by_target(target):
                if edge.kind not in _DEPENDENCY_EDGES or edge.source_qn in seen:
                    continue
                seen.add(edge.source_qn)
                source = graph.get_node(edge.source_qn)
                # A file node has no name a developer could answer with.
                if source is None or source.kind == NodeKind.FILE:
                    continue
                names.add(bare_name(source.qualified_name))
                reached.append(source.qualified_name)
        frontier = reached
    return sorted(names)


def _impact_prediction(node: GraphNode, graph: GraphStore) -> Challenge:
    """Generate: 'If you change X, what downstream code is affected?'."""
    name = bare_name(node.qualified_name)
    affected_names = _dependents(node, graph, depth=2)
    call_targets = [
        e.target_qn
        for e in graph.get_edges_by_source(node.qualified_name)
        if e.kind == EdgeKind.CALLS
    ]

    # Difficulty scales with number of affected nodes
    difficulty = min(max(1, len(affected_names) // 2), 4)

    direct_targets = [bare_name(t) for t in call_targets[:3]]

    return Challenge(
        id=_make_id(),
        type=ChallengeType.IMPACT_PREDICTION,
        knowledge_entry_id=f"graph:{node.qualified_name}",
        difficulty=difficulty,
        category="dependency",
        prompt=(
            f"If you change `{name}` in `{node.file_path}`, "
            f"what other code is affected? "
            f"List the functions/classes that would need review."
        ),
        context=(
            f"{name} directly calls: {', '.join(direct_targets) or 'nothing'}. "
            f"It lives in {node.file_path} (lines {node.line_start}-{node.line_end})."
        ),
        answer=", ".join(affected_names),
        hints=[
            f"{name} calls {len(call_targets)} function(s) directly",
            f"Think about what depends on {node.file_path}",
        ],
        scope_files=[node.file_path],
    )


def _dependency_trace(
    node: GraphNode,
    caller_names: list[str],
) -> Challenge:
    """Generate: 'What calls X?'."""
    name = bare_name(node.qualified_name)

    # Difficulty scales with caller count
    difficulty = min(max(1, len(caller_names)), 4)

    return Challenge(
        id=_make_id(),
        type=ChallengeType.DEPENDENCY_TRACE,
        knowledge_entry_id=f"graph:{node.qualified_name}",
        difficulty=difficulty,
        category="dependency",
        prompt=f"Name the functions or modules that call `{name}`.",
        context=(
            f"{name} is a {node.kind.value} in {node.file_path} "
            f"(lines {node.line_start}-{node.line_end})."
        ),
        # Names only: scoring compares words, and filler would dilute them.
        answer=", ".join(caller_names),
        hints=[
            f"Look at what imports or calls {name}",
            f"Check {node.file_path} for incoming edges",
        ],
        scope_files=[node.file_path],
    )
