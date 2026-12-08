"""The backend the app and the agent share."""

from __future__ import annotations

import sys

from agent_project.ports.backends.base import PortsBackend
from agent_project.ports.backends.fallback import FallbackPortsBackend
from agent_project.ports.backends.mac import MacPortsBackend

_backend: PortsBackend | None = None


def ports_backend() -> PortsBackend:
    """macOS gets the system-tool backend, everything else the fallback."""
    global _backend
    if _backend is None:
        _backend = (
            MacPortsBackend() if sys.platform == "darwin" else FallbackPortsBackend()
        )
    return _backend


def install_ports_backend(backend: PortsBackend | None) -> None:
    """Replace the shared backend (tests, demo)."""
    global _backend
    _backend = backend
