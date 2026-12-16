"""Citation-graph seam over memory-palace's KnowledgeGraph.

tome does not hard-depend on memory-palace: the two are isolated
plugins. The backend contract is expressed
as the :class:`GraphWriter` protocol, which memory-palace's
``KnowledgeGraph`` satisfies structurally, so no translation layer is
needed. A tome-native backend could implement the same protocol later.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from tome.models import CitationEdge

_PAPER_ENTITY = "paper"
# A citation is a definite link, so it enters the graph at full strength.
# The analyzer reads graph structure from synapses (weighted edges), not
# from temporal triples, so citation edges must be written as synapses to
# be visible to community detection and link prediction.
_CITATION_STRENGTH = 1.0


class GraphBackendUnavailable(RuntimeError):
    """Raised when no knowledge-graph backend can be loaded."""


@runtime_checkable
class GraphWriter(Protocol):
    """The minimal write surface tome needs from a knowledge graph."""

    def upsert_entity(
        self,
        entity_id: str,
        entity_type: str,
        name: str,
        metadata: dict[str, Any] | None = None,
    ) -> None: ...

    def create_synapse(
        self,
        source_id: str,
        target_id: str,
        strength: float = _CITATION_STRENGTH,
    ) -> int: ...


class CitationGraphWriter:
    """Write :class:`CitationEdge` batches into a knowledge graph.

    Each paper ID becomes a ``paper`` entity and each edge becomes a
    weighted ``citing -> cited`` synapse, the edge form the graph
    analyzer traverses for community detection and link prediction.
    Entity upserts are deduplicated within a batch; the backend upsert
    is idempotent regardless.
    """

    def __init__(self, backend: GraphWriter) -> None:
        self._backend = backend

    def write_edges(self, edges: list[CitationEdge]) -> int:
        """Write ``edges`` and return the number of edges written."""
        seen: set[str] = set()
        written = 0
        for edge in edges:
            for paper_id in (edge.citing_id, edge.cited_id):
                if paper_id not in seen:
                    self._backend.upsert_entity(paper_id, _PAPER_ENTITY, paper_id)
                    seen.add(paper_id)
            self._backend.create_synapse(
                edge.citing_id, edge.cited_id, _CITATION_STRENGTH
            )
            written += 1
        return written
