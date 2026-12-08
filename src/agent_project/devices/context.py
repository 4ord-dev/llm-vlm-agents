"""What a run needs to use devices: the hub and the owner's permission level."""

from __future__ import annotations

from dataclasses import dataclass

from agent_project.devices.hub import DeviceHub


@dataclass(frozen=True)
class DeviceContext:
    """Passed on the run's PolicyState; absent when the feature is off."""

    hub: DeviceHub
    level: str
