"""The service the app and the agent share, and the simulated-device switch."""

from __future__ import annotations

from agent_project.bluetooth.backends.base import BluetoothError
from agent_project.bluetooth.backends.bleak_backend import BleakBackend
from agent_project.bluetooth.backends.mock import MockBleBackend
from agent_project.bluetooth.service import BluetoothService

_service: BluetoothService | None = None
_simulated = False


def bluetooth_service() -> BluetoothService:
    """One service for the process, created on first use."""
    global _service
    if _service is None:
        _service = BluetoothService(MockBleBackend() if _simulated else BleakBackend())
    return _service


def install_bluetooth_service(service: BluetoothService | None) -> None:
    """Replace the shared service (tests, demo). The previous one is closed."""
    global _service
    if _service is not None and _service is not service:
        try:
            _service.close()
        except BluetoothError:
            pass
    _service = service


def set_simulated(simulated: bool) -> None:
    """Switch between the radio and the simulated peripherals."""
    global _simulated
    _simulated = simulated
    install_bluetooth_service(None)


def is_simulated() -> bool:
    """Whether the shared service uses simulated peripherals."""
    return _simulated
