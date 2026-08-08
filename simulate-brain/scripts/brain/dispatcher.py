from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .providers import ModelProvider
from .registry import capability
from .topology import CognitiveEdge, CognitiveTopology
from .workspace import Workspace


class CapabilityContractError(ValueError):
    pass


@dataclass(frozen=True)
class CapabilityContract:
    prompt: str
    schema: dict[str, Any]
    output_map: dict[str, str]


class IsolatedDispatcher:
    """Dispatch fresh role calls from allowlisted Workspace projections."""

    def __init__(self, provider: ModelProvider, topology: CognitiveTopology) -> None:
        self.provider = provider
        self.topology = topology

    def execute(
        self,
        name: str,
        contract: CapabilityContract,
        workspace: Workspace,
        tick: int,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        spec = capability(name)
        undeclared = set(contract.output_map.values()) - set(spec.writes)
        if undeclared:
            raise CapabilityContractError(
                f"{name} contract writes undeclared paths: {sorted(undeclared)}"
            )

        view = workspace.project(spec.reads)
        payload = {"kind": name, "workspace": view}
        if extra:
            payload["phase_input"] = extra
        result = self.provider.generate(contract.prompt, payload, contract.schema)

        unknown = set(result.data) - set(contract.output_map)
        missing = set(contract.output_map) - set(result.data)
        if unknown or missing:
            raise CapabilityContractError(
                f"{name} output mismatch; missing={sorted(missing)}, unknown={sorted(unknown)}"
            )
        for output_key, path in contract.output_map.items():
            workspace.write(path, result.data[output_key])
            self.topology.add(CognitiveEdge(name, path, "feedforward", tick))
        return result.usage

    def execute_transient(
        self,
        name: str,
        contract: CapabilityContract,
        workspace: Workspace,
        extra: dict[str, Any],
        phase_kind: str | None = None,
    ) -> tuple[dict[str, Any], dict[str, int]]:
        """Run an isolated collision/re-entry pass without committing role-owned keys."""
        spec = capability(name)
        view = workspace.project(spec.reads)
        result = self.provider.generate(
            contract.prompt,
            {"kind": phase_kind or name, "workspace": view, "phase_input": extra},
            contract.schema,
        )
        expected = set(contract.output_map)
        if set(result.data) != expected:
            raise CapabilityContractError(
                f"{name} transient output mismatch; expected={sorted(expected)}, got={sorted(result.data)}"
            )
        return result.data, result.usage
