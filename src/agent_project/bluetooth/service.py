"""One place the app and the agent share: scan results, connections, known list."""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from agent_project.bluetooth.backends.base import BleBackend, BluetoothError
from agent_project.bluetooth.classic import read_classic
from agent_project.bluetooth.constants import (
    AUTH_ALLOWED,
    HINT_AFTER_S,
    NOT_CONNECTED,
    NOT_WRITABLE,
    PERMISSION_HINT,
    PROP_WRITE,
    REGISTRY_FILE_NAME,
    UNKNOWN_CHARACTERISTIC,
    UNKNOWN_ID,
)
from agent_project.bluetooth.models import BleDevice, ClassicDevice, Service
from agent_project.paths import global_home


def permission_hint(found: int, scanned_s: float, authorization: str) -> str | None:
    """A fix-it hint when a full scan heard nothing and access is not confirmed."""
    if found or scanned_s < HINT_AFTER_S or authorization == AUTH_ALLOWED:
        return None
    return PERMISSION_HINT


class BluetoothService:
    """Blocking and thread-safe; the backend does the radio work."""

    def __init__(
        self,
        backend: BleBackend,
        registry_path: Path | None = None,
        classic_reader: Callable[[], list[ClassicDevice]] = read_classic,
    ) -> None:
        self.backend = backend
        self._path = registry_path or global_home() / REGISTRY_FILE_NAME
        self._classic_reader = classic_reader
        self._lock = threading.RLock()
        self._seen: dict[str, BleDevice] = {}
        self._known: dict[str, BleDevice] = self._load()
        self._trees: dict[str, list[Service]] = {}

    # ---- registry ---------------------------------------------------------

    def _load(self) -> dict[str, BleDevice]:
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return {
            key: BleDevice(key, item["name"], None, item["address"])
            for key, item in raw.items()
        }

    def _save(self) -> None:
        persistent = {
            key: {"name": device.name, "address": device.address}
            for key, device in self._known.items()
            if not device.simulated
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_suffix(".tmp")
        temp.write_text(json.dumps(persistent, indent=2), encoding="utf-8")
        os.replace(temp, self._path)

    # ---- reads ------------------------------------------------------------

    def scan(self, timeout_s: float) -> tuple[list[BleDevice], str | None]:
        """Devices heard, and a permission hint when none were."""
        found = self.backend.scan(timeout_s)
        with self._lock:
            self._seen = {device.id: device for device in found}
            connected = {i for i in self._trees}
        found = [replace(d, connected=d.id in connected) for d in found]
        hint = permission_hint(len(found), timeout_s, self.backend.authorization())
        return found, hint

    def known(self) -> list[BleDevice]:
        """Devices the owner connected to before, with connection state."""
        with self._lock:
            return [
                replace(device, connected=device.id in self._trees)
                for device in self._known.values()
            ]

    def classic(self) -> list[ClassicDevice]:
        """Paired classic devices; list-only."""
        return self._classic_reader()

    def services(self, device_id: str) -> list[Service]:
        """The GATT tree of a connected device."""
        with self._lock:
            return list(self._trees.get(device_id, []))

    def device(self, device_id: str) -> BleDevice:
        """A device from the last scan or the known list."""
        with self._lock:
            found = self._seen.get(device_id) or self._known.get(device_id)
        if found is None:
            raise BluetoothError(UNKNOWN_ID.format(item=device_id))
        return found

    # ---- actions ----------------------------------------------------------

    def connect(self, device_id: str) -> list[Service]:
        """Connect, remember the device and cache its GATT tree."""
        device = self.device(device_id)
        tree = self.backend.connect(device)
        with self._lock:
            self._trees[device_id] = tree
            self._known[device_id] = device
            self._save()
        return tree

    def disconnect(self, device_id: str) -> None:
        """Close the connection; the device stays known."""
        device = self.device(device_id)
        self.backend.disconnect(device)
        with self._lock:
            self._trees.pop(device_id, None)

    def forget(self, device_id: str) -> None:
        """Disconnect and drop the device from the local registry."""
        device = self.device(device_id)
        self.backend.disconnect(device)
        with self._lock:
            self._trees.pop(device_id, None)
            self._known.pop(device_id, None)
            self._save()

    def _characteristic(self, device: BleDevice, uuid: str):
        with self._lock:
            tree = self._trees.get(device.id)
        if tree is None:
            raise BluetoothError(NOT_CONNECTED.format(name=device.name))
        for service in tree:
            for characteristic in service.characteristics:
                if characteristic.uuid == uuid:
                    return characteristic
        raise BluetoothError(UNKNOWN_CHARACTERISTIC.format(uuid=uuid))

    def read(self, device_id: str, uuid: str) -> bytes:
        """Read one characteristic of a connected device."""
        device = self.device(device_id)
        self._characteristic(device, uuid)
        return self.backend.read(device, uuid)

    def write(self, device_id: str, uuid: str, data: bytes) -> None:
        """Write one writable characteristic of a connected device."""
        device = self.device(device_id)
        characteristic = self._characteristic(device, uuid)
        if not any(p.startswith(PROP_WRITE) for p in characteristic.properties):
            raise BluetoothError(NOT_WRITABLE)
        self.backend.write(device, uuid, data)

    def close(self) -> None:
        """Drop connections and stop the backend."""
        self.backend.close()
