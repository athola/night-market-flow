"""Codebase learning through knowledge extraction, challenges, and spaced repetition."""

from __future__ import annotations

from gauntlet.knowledge_store import KnowledgeStore
from gauntlet.ml import score_answer_quality
from gauntlet.models import (
    AnswerRecord,
    BankProblem,
    Challenge,
    ChallengeResult,
    ChallengeType,
    DeveloperProgress,
    Difficulty,
    EdgeKind,
    GraphEdge,
    GraphNode,
    KnowledgeEntry,
    NodeKind,
)
from gauntlet.problem_bank import load_bank

__version__ = "2.0.0"

__all__ = [
    "AnswerRecord",
    "BankProblem",
    "Challenge",
    "ChallengeResult",
    "ChallengeType",
    "DeveloperProgress",
    "Difficulty",
    "EdgeKind",
    "GraphEdge",
    "GraphNode",
    "KnowledgeEntry",
    "KnowledgeStore",
    "NodeKind",
    "load_bank",
    "score_answer_quality",
]
