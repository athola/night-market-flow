"""Community detection via Leiden algorithm with file-based fallback."""

from __future__ import annotations

import logging
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from gauntlet.graph import GraphStore
from gauntlet.models import EdgeKind, GraphEdge, GraphNode, NodeKind

_log = logging.getLogger(__name__)

# Edge weights by type for community detection
_EDGE_WEIGHTS: dict[EdgeKind, float] = {
    EdgeKind.CALLS: 1.0,
    EdgeKind.INHERITS: 0.8,
    EdgeKind.IMPLEMENTS: 0.7,
    EdgeKind.IMPORTS_FROM: 0.5,
    EdgeKind.TESTED_BY: 0.4,
    EdgeKind.CONTAINS: 0.3,
}

_MAX_COMMUNITY_SIZE = 50

# Cross-community edge-count thresholds for coupling warnings.
_COUPLING_WARNING_THRESHOLD = 10
_COUPLING_HIGH_SEVERITY_THRESHOLD = 20

_ALGORITHM_KEY = "community_algorithm"


@dataclass(frozen=True)
class CommunityRun:
    """One detection run: what ran, and whether it replaced the stored result."""

    communities: list[dict]
    algorithm: str
    stored: bool
    stored_algorithm: str | None


def detect_communities(
    graph: GraphStore,
    language: str | None = None,
) -> list[dict]:
    """Return the communities of :func:`run_detection`."""
    return run_detection(graph, language).communities


def run_detection(graph: GraphStore, language: str | None = None) -> CommunityRun:
    """Detect architectural communities in the graph.

    Uses the Leiden algorithm when igraph is available (the ``graph``
    extra), otherwise groups by file. A file grouping never replaces a
    stored Leiden result, or stored communities with no recorded algorithm.
    """
    all_nodes = graph.get_all_nodes()
    if language:
        all_nodes = [n for n in all_nodes if n.language == language]

    # Filter to meaningful nodes (skip Files)
    nodes = [n for n in all_nodes if n.kind not in (NodeKind.FILE,)]

    if not nodes:
        stored_as = graph.get_metadata(_ALGORITHM_KEY)
        return CommunityRun([], "none", False, stored_as)

    all_edges = graph.get_all_edges()

    # Try Leiden algorithm
    try:
        communities = _leiden_communities(nodes, all_edges)
        algorithm = "leiden"
    except (ImportError, AttributeError, ValueError, RuntimeError) as exc:
        _log.warning(
            "Leiden community detection failed (%s), using file-based fallback", exc
        )
        communities = _file_based_communities(nodes)
        algorithm = "file"

    # Subdivide large communities
    final: list[dict] = []
    for comm in communities:
        if len(comm["node_qns"]) > _MAX_COMMUNITY_SIZE:
            sub = _subdivide_community(comm, all_edges, graph)
            final.extend(sub)
        else:
            final.append(comm)

    # Calculate cohesion and store
    file_qns = {n.qualified_name for n in all_nodes if n.kind == NodeKind.FILE}
    cohesions = cohesion_by_community(
        [set(comm["node_qns"]) for comm in final], all_edges, ignore_qns=file_qns
    )
    for comm, cohesion in zip(final, cohesions):
        comm["cohesion"] = cohesion

    # store_communities replaces every stored row, so a language subset
    # would erase the other languages' communities. Only a full run
    # persists; a filtered one is computed and returned.
    stored_as = graph.get_metadata(_ALGORITHM_KEY)
    if stored_as is None and graph.has_communities():
        stored_as = "unknown"
    keeps_stored = algorithm == "file" and stored_as in ("leiden", "unknown")
    stored = language is None and not keeps_stored
    if stored:
        graph.store_communities(final)
        graph.set_metadata(_ALGORITHM_KEY, algorithm)
        stored_as = algorithm
    return CommunityRun(final, algorithm, stored, stored_as)


def _leiden_communities(
    nodes: list[GraphNode],
    edges: list[GraphEdge],
) -> list[dict]:
    """Detect communities using Leiden algorithm via igraph."""
    import igraph as ig  # noqa: PLC0415 - optional dep, lazy import

    qn_to_idx = {n.qualified_name: i for i, n in enumerate(nodes)}
    g = ig.Graph(n=len(nodes), directed=False)

    edge_list = []
    weights = []
    for edge in edges:
        src_idx = qn_to_idx.get(edge.source_qn)
        tgt_idx = qn_to_idx.get(edge.target_qn)
        if src_idx is not None and tgt_idx is not None and src_idx != tgt_idx:
            edge_list.append((src_idx, tgt_idx))
            weights.append(_EDGE_WEIGHTS.get(edge.kind, 0.5))

    if edge_list:
        g.add_edges(edge_list)
        partition = g.community_leiden(weights=weights, objective_function="modularity")
    else:
        partition = [[i] for i in range(len(nodes))]

    communities: list[dict] = []
    for members in partition:
        member_nodes = [nodes[i] for i in members]
        name = _generate_name(member_nodes)
        communities.append(
            {
                "name": name,
                "node_qns": [n.qualified_name for n in member_nodes],
            }
        )

    return communities


def _file_based_communities(nodes: list[GraphNode]) -> list[dict]:
    """Fallback: group nodes by file path."""
    by_file: dict[str, list[GraphNode]] = defaultdict(list)
    for node in nodes:
        by_file[node.file_path].append(node)

    communities: list[dict] = []
    for file_path, file_nodes in by_file.items():
        name = Path(file_path).stem
        communities.append(
            {
                "name": name,
                "node_qns": [n.qualified_name for n in file_nodes],
            }
        )

    return communities


def _subdivide_community(
    community: dict,
    all_edges: list[GraphEdge],
    graph: GraphStore,
) -> list[dict]:
    """Split a large community by sub-file grouping."""
    qns = set(community["node_qns"])
    by_file: dict[str, list[str]] = defaultdict(list)
    for qn in qns:
        node = graph.get_node(qn)
        if node:
            by_file[node.file_path].append(qn)

    if len(by_file) <= 1:
        return [community]

    result: list[dict] = []
    for file_path, file_qns in by_file.items():
        name = f"{community['name']}/{Path(file_path).stem}"
        result.append(
            {
                "name": name,
                "node_qns": file_qns,
            }
        )

    return result


def _generate_name(nodes: list[GraphNode]) -> str:
    """Generate a descriptive name for a community."""
    if not nodes:
        return "unknown"

    # Most common file stem
    stems = [Path(n.file_path).stem for n in nodes]
    stem_counts = Counter(stems)
    common_stem = stem_counts.most_common(1)[0][0]

    # Check for dominant class
    class_nodes = [n for n in nodes if n.kind == NodeKind.CLASS]
    if len(class_nodes) > len(nodes) * 0.4:
        class_names = Counter(n.qualified_name.rsplit("::", 1)[-1] for n in class_nodes)
        dominant = class_names.most_common(1)[0][0]
        return f"{common_stem}-{dominant}"

    return common_stem


def cohesion_by_community(
    communities: Sequence[set[str]],
    all_edges: Iterable[GraphEdge],
    ignore_qns: set[str] | frozenset[str] = frozenset(),
) -> list[float]:
    """Return internal / (internal + external) edges for each community.

    Edges touching ``ignore_qns`` are left out. File nodes go there: no
    community holds one, so a file's CONTAINS edge would otherwise count
    as external coupling for every class it defines.

    Each edge is credited to the communities holding its endpoints: internal
    to those holding both, external to those holding one. A walk per
    community instead cost communities times edges.
    """
    member_of: dict[str, set[int]] = {}
    for index, qns in enumerate(communities):
        for qn in qns:
            member_of.setdefault(qn, set()).add(index)
    internal = [0] * len(communities)
    external = [0] * len(communities)
    none: set[int] = set()

    for edge in all_edges:
        if edge.source_qn in ignore_qns or edge.target_qn in ignore_qns:
            continue
        src = member_of.get(edge.source_qn, none)
        tgt = member_of.get(edge.target_qn, none)
        if not src and not tgt:
            continue
        for index in src & tgt:
            internal[index] += 1
        for index in src ^ tgt:
            external[index] += 1

    return [
        round(inside / (inside + outside), 4) if inside + outside else 0.0
        for inside, outside in zip(internal, external)
    ]


def get_architecture_overview(graph: GraphStore) -> dict:
    """Generate architecture overview with coupling warnings."""
    run = run_detection(graph)
    communities = run.communities

    warnings: list[dict] = []
    all_edges = graph.get_all_edges()

    # Count cross-community edges per pair in one pass over the edges.
    # Scanning every edge for every pair was O(C^2 * E): 5.5 s at 146
    # communities, where unconnected nodes form singleton communities.
    community_of = {
        qn: index for index, c in enumerate(communities) for qn in c["node_qns"]
    }
    pair_counts: Counter[tuple[int, int]] = Counter()
    for edge in all_edges:
        source = community_of.get(edge.source_qn)
        target = community_of.get(edge.target_qn)
        if source is not None and target is not None and source != target:
            pair_counts[(min(source, target), max(source, target))] += 1
    for (i, j), cross_edges in sorted(pair_counts.items()):
        if cross_edges > _COUPLING_WARNING_THRESHOLD:
            warnings.append(
                {
                    "communities": [communities[i]["name"], communities[j]["name"]],
                    "coupling_strength": cross_edges,
                    "severity": (
                        "high"
                        if cross_edges > _COUPLING_HIGH_SEVERITY_THRESHOLD
                        else "medium"
                    ),
                }
            )

    return {
        "communities": [
            {
                "name": c["name"],
                "node_count": len(c["node_qns"]),
                "cohesion": c.get("cohesion", 0.0),
                "members": c["node_qns"],
            }
            for c in communities
        ],
        "warnings": warnings,
        "coupling": [
            {
                "communities": [communities[i]["name"], communities[j]["name"]],
                "edges": count,
            }
            for (i, j), count in sorted(pair_counts.items())
        ],
        "total_communities": len(communities),
        "algorithm": run.algorithm,
        "stored": run.stored,
        "stored_algorithm": run.stored_algorithm,
    }
