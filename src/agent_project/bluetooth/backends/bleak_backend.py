"""Real Bluetooth LE through bleak, on its own asyncio thread."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Coroutine
from importlib import import_module
from typing import Any, TypeVar

from agent_project.bluetooth.backends.base import BluetoothError
from agent_project.bluetooth.constants import (
    AUTH_ALLOWED,
    AUTH_DENIED,
    AUTH_UNKNOWN,
    CALL_TIMEOUT_S,
    CB_AUTH_ALLOWED_ALWAYS,
    CB_AUTH_DENIED,
    CB_AUTH_RESTRICTED,
    CHARACTERISTIC_NAMES,
    FAILED,
    NOT_CONNECTED,
    NOT_INSTALLED,
)
from agent_project.bluetooth.ids import device_id
from agent_project.bluetooth.models import BleDevice, Characteristic, Service

T = TypeVar("T")
LOOP_JOIN_S = 2.0
SCAN_POLL_S = 0.1


def _bleak() -> Any:
    try:
        return import_module("bleak")
    except ImportError as error:
        raise BluetoothError(NOT_INSTALLED) from error


class BleakBackend:
    """bleak returns platform UUIDs, not MACs; ids are hashes of them."""

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._clients: dict[str, Any] = {}
        self._lock = threading.Lock()
        self._stop_scan = threading.Event()

    def _run(self, work: Coroutine[Any, Any, T], timeout_s: float) -> T:
        with self._lock:
            if self._loop is None:
                self._loop = asyncio.new_event_loop()
                self._thread = threading.Thread(
                    target=self._loop.run_forever, daemon=True, name="ble"
                )
                self._thread.start()
        future = asyncio.run_coroutine_threadsafe(work, self._loop)
        try:
            return future.result(timeout_s + CALL_TIMEOUT_S)
        except BluetoothError:
            raise
        except Exception as error:  # noqa: BLE001 - bleak raises many types
            raise BluetoothError(FAILED.format(reason=error)) from error

    def scan(self, timeout_s: float) -> list[BleDevice]:
        module = _bleak()

        self._stop_scan.clear()

        async def work() -> list[BleDevice]:
            found: dict[str, tuple[Any, Any]] = {}

            def heard(device: Any, advert: Any) -> None:
                found[device.address] = (device, advert)

            scanner = module.BleakScanner(detection_callback=heard)
            await scanner.start()
            try:
                waited = 0.0
                while waited < timeout_s and not self._stop_scan.is_set():
                    await asyncio.sleep(SCAN_POLL_S)
                    waited += SCAN_POLL_S
            finally:
                await scanner.stop()
            return [
                BleDevice(
                    device_id(address),
                    device.name or advert.local_name or "",
                    advert.rssi,
                    address,
                    connected=address in self._clients,
                )
                for address, (device, advert) in found.items()
            ]

        return self._run(work(), timeout_s)

    def stop_scan(self) -> None:
        self._stop_scan.set()

    def connect(self, device: BleDevice) -> list[Service]:
        module = _bleak()

        async def work() -> list[Service]:
            client = self._clients.get(device.address)
            if client is None:
                client = module.BleakClient(device.address)
                await client.connect()
                self._clients[device.address] = client
            return [
                Service(
                    service.uuid,
                    CHARACTERISTIC_NAMES.get(service.uuid, service.description),
                    tuple(
                        Characteristic(
                            char.uuid,
                            CHARACTERISTIC_NAMES.get(char.uuid, char.description),
                            tuple(char.properties),
                        )
                        for char in service.characteristics
                    ),
                )
                for service in client.services
            ]

        return self._run(work(), CALL_TIMEOUT_S)

    def _client(self, device: BleDevice) -> Any:
        client = self._clients.get(device.address)
        if client is None:
            raise BluetoothError(NOT_CONNECTED.format(name=device.name))
        return client

    def disconnect(self, device: BleDevice) -> None:
        client = self._clients.pop(device.address, None)
        if client is not None:
            self._run(client.disconnect(), CALL_TIMEOUT_S)

    def read(self, device: BleDevice, uuid: str) -> bytes:
        client = self._client(device)
        return bytes(self._run(client.read_gatt_char(uuid), CALL_TIMEOUT_S))

    def write(self, device: BleDevice, uuid: str, data: bytes) -> None:
        client = self._client(device)
        self._run(client.write_gatt_char(uuid, data, response=True), CALL_TIMEOUT_S)

    def authorization(self) -> str:
        """CoreBluetooth's answer when pyobjc is present, otherwise unknown."""
        try:
            module = import_module("CoreBluetooth")
            state = int(module.CBManager.authorization())
        except (ImportError, AttributeError):
            return AUTH_UNKNOWN
        if state == CB_AUTH_ALLOWED_ALWAYS:
            return AUTH_ALLOWED
        if state in (CB_AUTH_DENIED, CB_AUTH_RESTRICTED):
            return AUTH_DENIED
        return AUTH_UNKNOWN

    def close(self) -> None:
        for client in list(self._clients.values()):
            try:
                self._run(client.disconnect(), CALL_TIMEOUT_S)
            except BluetoothError:
                continue
        self._clients.clear()
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._loop.stop)
            if self._thread is not None:
                self._thread.join(LOOP_JOIN_S)
            self._loop = None
