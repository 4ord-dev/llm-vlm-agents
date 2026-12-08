"""What a ports backend must do. Blocking calls; the caller picks the thread."""

from __future__ import annotations

from typing import Protocol

from agent_project.ports.models import PortsSnapshot


class PortsError(Exception):
    """A failure with a message the owner can read."""


class PortsBackend(Protocol):
    """Read the ports and act on one external volume or the display settings."""

    def snapshot(self, *, force: bool = False) -> PortsSnapshot:
        """The current state; may be up to ten seconds old unless `force`."""
        ...

    def eject(self, bsd_name: str) -> None:
        """Eject a volume the last snapshot listed as external."""
        ...

    def open_display_settings(self) -> None:
        """Open the system's display settings."""
        ...
