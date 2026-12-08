"""What a run needs to use Bluetooth: the service and the permission level."""

from __future__ import annotations

from dataclasses import dataclass

from agent_project.bluetooth.service import BluetoothService


@dataclass(frozen=True)
class BluetoothContext:
    """Passed on the run's PolicyState; absent when the feature is off."""

    service: BluetoothService
    level: str
