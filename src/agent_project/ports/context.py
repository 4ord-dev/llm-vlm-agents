"""What a run needs to use ports: the backend and the owner's permission level."""

from __future__ import annotations

from dataclasses import dataclass

from agent_project.ports.backends.base import PortsBackend


@dataclass(frozen=True)
class PortsContext:
    """Passed on the run's PolicyState; absent when the feature is off."""

    backend: PortsBackend
    level: str
