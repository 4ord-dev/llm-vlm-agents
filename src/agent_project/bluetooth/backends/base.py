"""What a Bluetooth backend must do. Blocking calls; the caller picks the thread."""

from __future__ import annotations

from typing import Protocol

from agent_project.bluetooth.models import BleDevice, Service


class BluetoothError(Exception):
    """A failure with a message the owner can read."""


class BleBackend(Protocol):
    """Scan, connect and move bytes. Never decides whether it is allowed."""

    def scan(self, timeout_s: float) -> list[BleDevice]:
        """Peripherals heard within `timeout_s`."""
        ...

    def stop_scan(self) -> None:
        """End a running scan early; the devices heard so far are returned."""
        ...

    def connect(self, device: BleDevice) -> list[Service]:
        """Open a connection and return the GATT tree."""
        ...

    def disconnect(self, device: BleDevice) -> None:
        """Close the connection if open."""
        ...

    def read(self, device: BleDevice, uuid: str) -> bytes:
        """Read one characteristic."""
        ...

    def write(self, device: BleDevice, uuid: str, data: bytes) -> None:
        """Write one characteristic."""
        ...

    def authorization(self) -> str:
        """allowed, denied or unknown: whether this process may use Bluetooth."""
        ...

    def close(self) -> None:
        """Drop every connection and stop the worker."""
        ...
