"""The hub the app and the agent share, and the choice of backend."""

from __future__ import annotations

from agent_project.devices.backends.base import DeviceBackend
from agent_project.devices.backends.lan import LanBackend
from agent_project.devices.hub import DeviceHub

_hub: DeviceHub | None = None


def make_backend() -> DeviceBackend:
    """The LAN backend; raises BackendError when the extra is not installed."""
    return LanBackend()


def device_hub() -> DeviceHub:
    """One hub for the process, created on first use."""
    global _hub
    if _hub is None:
        _hub = DeviceHub(make_backend())
    return _hub


def install_hub(hub: DeviceHub | None) -> None:
    """Replace the shared hub (tests, demo). The previous one is closed."""
    global _hub
    if _hub is not None and _hub is not hub:
        _hub.close()
    _hub = hub
