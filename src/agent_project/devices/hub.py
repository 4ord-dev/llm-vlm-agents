"""The device hub: a registry of known devices and a thread running the backend."""

from __future__ import annotations

import asyncio
import json
import os
import re
import threading
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypeVar

from agent_project.devices.backends.base import BackendError, DeviceBackend
from agent_project.devices.constants import (
    ACTIVITY_MAX,
    ADDRESS_PATTERN,
    BAD_ADDRESS,
    CMD_LIST_PORTS,
    CMD_LIST_TOOLS,
    DESK_ID_BYTES,
    HUB_CALL_MARGIN_S,
    MAX_PORT,
    REGISTRY_FILE_NAME,
    REQUEST_TIMEOUT_S,
    SECRET_PREFIX,
    TOOLS_ABSENT,
    TOOLS_HASH_KEY,
    TOOLS_SAME,
    TOOLS_UPDATED,
    VIRTUAL_ID_PREFIX,
)
from agent_project.devices.models import Device, Found
from agent_project.devices.port_check import spec_key
from agent_project.keychain import read_secret, write_secret
from agent_project.paths import global_home

T = TypeVar("T")
UNKNOWN_DEVICE = "No device with id {device_id}. Use list_devices."
NOT_PAIRED = "{name} is not paired. Ask the owner for the code shown on it."
KEY_SESSION_ONLY = "The key is kept for this session only (no keychain)."
ActivityListener = Callable[[str], None]


def _tool_names(listed: dict[str, Any]) -> list[str]:
    raw = listed.get("tools") if isinstance(listed, dict) else None
    if not isinstance(raw, list):
        return []
    names: list[str] = []
    for item in raw:
        if isinstance(item, dict) and isinstance(item.get("name"), str):
            names.append(item["name"])
        elif isinstance(item, str):
            names.append(item)
    return names


def _now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


class DeviceHub:
    """Blocking, thread-safe calls over an asyncio loop that lives in a thread."""

    def __init__(
        self,
        backend: DeviceBackend,
        registry_path: Path | None = None,
        *,
        persist_keys: bool = True,
    ):
        self._backend = backend
        self._persist_keys = persist_keys
        self._path = registry_path or global_home() / REGISTRY_FILE_NAME
        self._lock = threading.RLock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._session_keys: dict[str, bytes] = {}
        self._activity: list[str] = []
        self._listeners: list[ActivityListener] = []
        self._desk_id, self._devices = self._load()
        self.port_specs: dict[str, list[Any]] = {}

    # ---- registry ---------------------------------------------------------

    def _load(self) -> tuple[str, list[Device]]:
        try:
            loaded = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            loaded = {}
        desk_id = loaded.get("desk_id") if isinstance(loaded, dict) else None
        records = loaded.get("devices", []) if isinstance(loaded, dict) else []
        devices = [
            Device.from_record(item) for item in records if isinstance(item, dict)
        ]
        return str(desk_id or os.urandom(DESK_ID_BYTES).hex()), devices

    def _save(self) -> None:
        payload = {
            "desk_id": self._desk_id,
            "devices": [item.to_record() for item in self._devices],
        }
        self._path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _next_id(self) -> str:
        used = [
            int(item.id.removeprefix(VIRTUAL_ID_PREFIX))
            for item in self._devices
            if item.id.removeprefix(VIRTUAL_ID_PREFIX).isdigit()
        ]
        return f"{VIRTUAL_ID_PREFIX}{max(used, default=0) + 1}"

    # ---- activity ---------------------------------------------------------

    def add_listener(self, listener: ActivityListener) -> None:
        self._listeners.append(listener)

    def activity(self) -> list[str]:
        return list(self._activity)

    def _note(self, text: str) -> None:
        line = f"{datetime.now().strftime('%H:%M:%S')}  {text}"
        self._activity = [*self._activity, line][-ACTIVITY_MAX:]
        for listener in self._listeners:
            listener(line)

    # ---- loop -------------------------------------------------------------

    def _run(self, coroutine: Coroutine[Any, Any, T], timeout: float) -> T:
        with self._lock:
            if self._loop is None:
                self._loop = asyncio.new_event_loop()
                self._thread = threading.Thread(
                    target=self._loop.run_forever, name="device-hub", daemon=True
                )
                self._thread.start()
            loop = self._loop
        future = asyncio.run_coroutine_threadsafe(coroutine, loop)
        try:
            return future.result(timeout + HUB_CALL_MARGIN_S)
        except TimeoutError as error:
            future.cancel()
            raise BackendError("The device did not answer in time.") from error

    def close(self) -> None:
        """Stop the loop thread and the backend."""
        if self._loop is None:
            return
        try:
            self._run(self._backend.close(), REQUEST_TIMEOUT_S)
        except BackendError:
            pass
        self._loop.call_soon_threadsafe(self._loop.stop)
        if self._thread is not None:
            self._thread.join(REQUEST_TIMEOUT_S)
        self._loop = None

    # ---- keys -------------------------------------------------------------

    def _key_of(self, device: Device) -> bytes | None:
        session = self._session_keys.get(device.key)
        if session is not None:
            return session
        stored = read_secret(SECRET_PREFIX + device.key) if self._persist_keys else ""
        return bytes.fromhex(stored) if stored else None

    def _keep_key(self, device: Device, key: bytes) -> bool:
        self._session_keys[device.key] = key
        if not self._persist_keys:
            return True
        return write_secret(SECRET_PREFIX + device.key, key.hex())

    # ---- queries ----------------------------------------------------------

    def list_devices(self) -> list[Device]:
        with self._lock:
            for item in self._devices:
                item.paired = self._key_of(item) is not None
            return list(self._devices)

    def device(self, device_id: str) -> Device:
        for item in self.list_devices():
            if item.id == device_id:
                return item
        raise BackendError(UNKNOWN_DEVICE.format(device_id=device_id))

    # ---- actions ----------------------------------------------------------

    def discover(self, timeout_s: float) -> list[Device]:
        """Look on the network, add new devices, and refresh online flags."""
        found = self._run(self._backend.discover(timeout_s), timeout_s)
        with self._lock:
            seen = {item.key for item in found}
            for item in self._devices:
                item.online = item.key in seen
            for entry in found:
                self._merge(entry)
            self._save()
        self._note(f"discover: {len(found)} found")
        return self.list_devices()

    def add_by_address(self, address: str) -> Device:
        """Probe `host:port` directly (no zeroconf) and add the device it names."""
        text = address.strip()
        host, _sep, port = text.rpartition(":")
        if not re.fullmatch(ADDRESS_PATTERN, text) or int(port) > MAX_PORT or not host:
            raise BackendError(BAD_ADDRESS)
        found = self._run(self._backend.probe(text, self._desk_id), REQUEST_TIMEOUT_S)
        with self._lock:
            self._merge(found)
            self._save()
        self._note(f"added by address: {found.name}")
        return next(item for item in self._devices if item.key == found.key)

    def _merge(self, entry: Found) -> None:
        known = next((item for item in self._devices if item.key == entry.key), None)
        if known is None:
            known = Device(id=self._next_id(), key=entry.key, name=entry.name)
            self._devices.append(known)
        known.name = entry.name
        known.address = entry.address
        known.capabilities = list(entry.capabilities)
        known.simulated = entry.simulated
        known.online = True
        known.last_seen = _now()

    def pair(self, device_id: str, code: str) -> Device:
        device = self.device(device_id)
        key = self._run(self._backend.pair(device, code.strip(), self._desk_id), 0)
        kept = self._keep_key(device, key)
        with self._lock:
            device.paired = True
            device.last_seen = _now()
            self._save()
        self._note(f"paired {device.name}" + ("" if kept else f" ({KEY_SESSION_ONLY})"))
        return device

    def connect(self, device_id: str) -> Device:
        """Hello with the stored key, then refresh tools and the path mode."""
        device = self.device(device_id)
        if self._key_of(device) is None:
            raise BackendError(NOT_PAIRED.format(name=device.name))
        found = self._run(
            self._backend.probe(device.address, self._desk_id), REQUEST_TIMEOUT_S
        )
        with self._lock:
            device.capabilities = list(found.capabilities)
            device.allowed_tools = list(found.capabilities)
            device.online = True
            device.last_seen = _now()
            self._save()
        info = self.send(device_id, "info", {})
        ports: list[dict[str, Any]] = []
        if CMD_LIST_PORTS in device.allowed_tools:
            listed = self.send(device_id, CMD_LIST_PORTS, {})
            raw = listed.get("ports") if isinstance(listed, dict) else None
            if isinstance(raw, list):
                ports = [item for item in raw if isinstance(item, dict)]
        with self._lock:
            device.path_mode = str(info.get("path_mode", ""))
            device.companion_version = str(info.get("companion_version", ""))
            device.can_update = info.get("can_update") is True
            device.ports = ports
            prefix = spec_key(device_id, "")
            self.port_specs = {
                key: value
                for key, value in self.port_specs.items()
                if not key.startswith(prefix)
            }
            self._save()
        self.sync_tools(device_id, info)
        self._note(f"connected {device.name}")
        return device

    def sync_tools(self, device_id: str, reply: dict[str, Any]) -> str:
        """Re-read tools when the hash changed. No hash means an old companion."""
        device = self.device(device_id)
        digest = reply.get(TOOLS_HASH_KEY) if isinstance(reply, dict) else None
        if not isinstance(digest, str) or digest == "":
            return TOOLS_ABSENT
        if digest == device.tools_hash or device.tools_hash == "":
            if device.tools_hash == "":
                with self._lock:
                    device.tools_hash = digest
                    self._save()
            return TOOLS_SAME
        listed = self.send(device_id, CMD_LIST_TOOLS, {})
        names = _tool_names(listed)
        catalog = listed.get("local_tools") if isinstance(listed, dict) else None
        schemas: list[dict[str, Any]] = []
        if isinstance(catalog, list):
            schemas = [dict(item) for item in catalog if isinstance(item, dict)]
        with self._lock:
            device.tools_hash = digest
            if names:
                device.allowed_tools = names
            device.tool_catalog = schemas
            self._save()
        self._note(f"tools updated {device.name}")
        return TOOLS_UPDATED

    def send(
        self, device_id: str, command: str, args: dict[str, Any]
    ) -> dict[str, Any]:
        """Run one companion command on a paired device."""
        device = self.device(device_id)
        key = self._key_of(device)
        if key is None:
            raise BackendError(NOT_PAIRED.format(name=device.name))
        try:
            result = self._run(
                self._backend.request(device, key, self._desk_id, command, args),
                REQUEST_TIMEOUT_S,
            )
        except BackendError as error:
            self._note(f"{command} {device.name}: {error}")
            raise
        with self._lock:
            device.online = True
            device.last_seen = _now()
            self._save()
        self._note(f"{command} {device.name}: ok")
        return result

    def disconnect(self, device_id: str) -> Device:
        """Drop the live state; the pairing stays."""
        device = self.device(device_id)
        device.online = False
        self._note(f"disconnected {device.name}")
        return device

    def forget(self, device_id: str) -> None:
        """Remove the device and its key."""
        device = self.device(device_id)
        with self._lock:
            self._devices = [item for item in self._devices if item.id != device_id]
            self._session_keys.pop(device.key, None)
            if self._persist_keys:
                write_secret(SECRET_PREFIX + device.key, "")
            self._save()
        self._note(f"forgot {device.name}")

    def set_trusted(self, device_id: str, trusted: bool) -> None:
        device = self.device(device_id)
        with self._lock:
            device.trusted = trusted
            self._save()
        self._note(f"{'trusted' if trusted else 'untrusted'} {device.name}")
