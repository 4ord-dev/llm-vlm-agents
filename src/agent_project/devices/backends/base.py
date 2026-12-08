"""What a device backend must do. The hub never knows which one it has."""

from __future__ import annotations

from typing import Any, Protocol

from agent_project.devices.models import Device, Found


class BackendError(Exception):
    """A failure with a message the owner can read."""


class DeviceBackend(Protocol):
    """Async operations; the hub runs them on its own event loop thread."""

    async def discover(self, timeout_s: float) -> list[Found]:
        """Devices answering on the network within `timeout_s`."""
        ...

    async def probe(self, address: str, desk_id: str) -> Found:
        """Ask the companion at `host:port` who it is, without discovery."""
        ...

    async def pair(self, device: Device, code: str, desk_id: str) -> bytes:
        """Prove the code to the device; return the shared key."""
        ...

    async def request(
        self,
        device: Device,
        key: bytes,
        desk_id: str,
        command: str,
        args: dict[str, str],
    ) -> dict[str, Any]:
        """Run one whitelisted command and return the device's answer."""
        ...

    async def close(self) -> None:
        """Release sockets and browsers."""
        ...
