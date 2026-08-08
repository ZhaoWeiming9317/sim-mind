from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Iterable


NAMESPACES = (
    "input", "state", "meta", "signals", "spotlight", "drift", "ltm",
    "evidence", "think", "lateral", "causal", "critic", "arbitration", "grounding",
    "memory", "report",
)


class WorkspaceAccessError(ValueError):
    pass


@dataclass
class Workspace:
    """Ephemeral per-tick blackboard. Roles receive projections, never this object."""

    data: dict[str, dict[str, Any]] = field(
        default_factory=lambda: {namespace: {} for namespace in NAMESPACES}
    )

    def read(self, path: str, default: Any = None) -> Any:
        namespace, key = self._split(path)
        if key == "*":
            return deepcopy(self.data[namespace])
        current: Any = self.data[namespace]
        for part in key.split("."):
            if not isinstance(current, dict) or part not in current:
                return deepcopy(default)
            current = current[part]
        return deepcopy(current)

    def write(self, path: str, value: Any) -> None:
        namespace, key = self._split(path)
        if key == "*":
            if not isinstance(value, dict):
                raise WorkspaceAccessError("wildcard writes require a mapping")
            self.data[namespace] = deepcopy(value)
            return
        current = self.data[namespace]
        parts = key.split(".")
        for part in parts[:-1]:
            nested = current.setdefault(part, {})
            if not isinstance(nested, dict):
                raise WorkspaceAccessError(f"cannot write through scalar path: {path}")
            current = nested
        current[parts[-1]] = deepcopy(value)

    def project(self, paths: Iterable[str]) -> dict[str, Any]:
        """Build a fresh allowlisted context with no shared mutable references."""
        projection: dict[str, Any] = {}
        for path in paths:
            namespace, key = self._split(path)
            if key == "*":
                projection[namespace] = deepcopy(self.data[namespace])
                continue
            value = self.read(path)
            current = projection.setdefault(namespace, {})
            parts = key.split(".")
            for part in parts[:-1]:
                current = current.setdefault(part, {})
            current[parts[-1]] = value
        return projection

    def snapshot(self) -> dict[str, dict[str, Any]]:
        return deepcopy(self.data)

    @staticmethod
    def _split(path: str) -> tuple[str, str]:
        if "." not in path:
            raise WorkspaceAccessError(f"workspace path must contain a namespace: {path}")
        namespace, key = path.split(".", 1)
        if namespace not in NAMESPACES:
            raise WorkspaceAccessError(f"unknown workspace namespace: {namespace}")
        return namespace, key
