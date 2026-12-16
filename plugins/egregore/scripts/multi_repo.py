"""Multi-repository support for egregore orchestration."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class RepoConfig:
    """Configuration for a single repository in a multi-repo setup."""

    name: str
    path: str
    default_branch: str = "master"
    labels: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a plain dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RepoConfig:
        """Deserialize from a plain dictionary."""
        known = {"name", "path", "default_branch", "labels"}
        filtered = {k: v for k, v in data.items() if k in known}
        return cls(**filtered)


@dataclass
class CrossRepoDependency:
    """A dependency between work items across repositories."""

    source_item_id: str
    source_repo: str
    target_item_id: str
    target_repo: str
    dependency_type: str = "blocks"  # blocks, relates_to, triggers

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a plain dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CrossRepoDependency:
        """Deserialize from a plain dictionary."""
        known = {
            "source_item_id",
            "source_repo",
            "target_item_id",
            "target_repo",
            "dependency_type",
        }
        filtered = {k: v for k, v in data.items() if k in known}
        return cls(**filtered)


@dataclass
class MultiRepoManifest:
    """Extended manifest supporting multiple repositories."""

    repos: list[RepoConfig] = field(default_factory=list)
    cross_repo_deps: list[CrossRepoDependency] = field(default_factory=list)

    def get_blocking_deps(
        self,
        item_id: str,
        repo_name: str,
    ) -> list[CrossRepoDependency]:
        """Get dependencies that block a specific work item."""
        return [
            dep
            for dep in self.cross_repo_deps
            if dep.target_item_id == item_id
            and dep.target_repo == repo_name
            and dep.dependency_type == "blocks"
        ]

    def to_dict(self) -> dict[str, Any]:
        """Serialize the entire manifest to a plain dictionary."""
        return {
            "repos": [r.to_dict() for r in self.repos],
            "cross_repo_deps": [d.to_dict() for d in self.cross_repo_deps],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MultiRepoManifest:
        """Deserialize from a plain dictionary."""
        manifest = cls()
        manifest.repos = [RepoConfig.from_dict(r) for r in data.get("repos", [])]
        manifest.cross_repo_deps = [
            CrossRepoDependency.from_dict(d) for d in data.get("cross_repo_deps", [])
        ]
        return manifest
