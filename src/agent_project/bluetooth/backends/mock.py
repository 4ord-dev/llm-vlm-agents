"""Simulated peripherals: a heart-rate strap and a writable LED lamp."""

from __future__ import annotations

from agent_project.bluetooth.backends.base import BluetoothError
from agent_project.bluetooth.constants import (
    AUTH_ALLOWED,
    CHARACTERISTIC_NAMES,
    MOCK_HEART_ADDRESS,
    MOCK_HEART_FLAGS,
    MOCK_HEART_NAME,
    MOCK_HEART_RATE_BPM,
    MOCK_LED_ADDRESS,
    MOCK_LED_NAME,
    MOCK_RSSI_HEART,
    MOCK_RSSI_LED,
    PROP_NOTIFY,
    PROP_READ,
    PROP_WRITE,
    UNKNOWN_CHARACTERISTIC,
    UUID_HEART_MEASUREMENT,
    UUID_HEART_SERVICE,
    UUID_LED_SERVICE,
    UUID_LED_STATE,
)
from agent_project.bluetooth.ids import device_id
from agent_project.bluetooth.models import BleDevice, Characteristic, Service


def _service(service_uuid: str, char_uuid: str, *props: str) -> Service:
    characteristic = Characteristic(
        char_uuid, CHARACTERISTIC_NAMES[char_uuid], tuple(props)
    )
    return Service(service_uuid, CHARACTERISTIC_NAMES[service_uuid], (characteristic,))


class MockBleBackend:
    """Deterministic and offline. `led` holds the last byte written."""

    def __init__(self, *, authorization: str = AUTH_ALLOWED) -> None:
        self._authorization = authorization
        self.led = b"\x00"
        self.connected: set[str] = set()
        self.writes: list[tuple[str, bytes]] = []
        self._devices = [
            BleDevice(
                device_id(MOCK_HEART_ADDRESS),
                MOCK_HEART_NAME,
                MOCK_RSSI_HEART,
                MOCK_HEART_ADDRESS,
                simulated=True,
            ),
            BleDevice(
                device_id(MOCK_LED_ADDRESS),
                MOCK_LED_NAME,
                MOCK_RSSI_LED,
                MOCK_LED_ADDRESS,
                simulated=True,
            ),
        ]
        self._trees = {
            MOCK_HEART_ADDRESS: [
                _service(
                    UUID_HEART_SERVICE, UUID_HEART_MEASUREMENT, PROP_READ, PROP_NOTIFY
                )
            ],
            MOCK_LED_ADDRESS: [
                _service(UUID_LED_SERVICE, UUID_LED_STATE, PROP_READ, PROP_WRITE)
            ],
        }

    def scan(self, timeout_s: float) -> list[BleDevice]:
        if self._authorization != AUTH_ALLOWED:
            return []
        return list(self._devices)

    def stop_scan(self) -> None:
        return None

    def connect(self, device: BleDevice) -> list[Service]:
        self.connected.add(device.address)
        return self._trees[device.address]

    def disconnect(self, device: BleDevice) -> None:
        self.connected.discard(device.address)

    def read(self, device: BleDevice, uuid: str) -> bytes:
        if uuid == UUID_HEART_MEASUREMENT and device.address == MOCK_HEART_ADDRESS:
            return bytes([MOCK_HEART_FLAGS, MOCK_HEART_RATE_BPM])
        if uuid == UUID_LED_STATE and device.address == MOCK_LED_ADDRESS:
            return self.led
        raise BluetoothError(UNKNOWN_CHARACTERISTIC.format(uuid=uuid))

    def write(self, device: BleDevice, uuid: str, data: bytes) -> None:
        if uuid != UUID_LED_STATE or device.address != MOCK_LED_ADDRESS:
            raise BluetoothError(UNKNOWN_CHARACTERISTIC.format(uuid=uuid))
        self.led = data
        self.writes.append((uuid, data))

    def authorization(self) -> str:
        return self._authorization

    def close(self) -> None:
        self.connected.clear()
