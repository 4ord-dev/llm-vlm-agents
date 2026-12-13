"""Send the bundled companion sources to a paired device and reconnect."""

from __future__ import annotations

import base64
import hashlib
import re
from pathlib import Path

from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    STATUS_CONFIRMATION_REQUIRED,
    STATUS_DENIED,
    STATUS_INVALID,
    STATUS_OK,
)
from agent_project.devices.backends.base import BackendError
from agent_project.devices.constants import (
    CMD_UPDATE,
    UPDATE_ACTION,
    UPDATE_CHUNK_BYTES,
)
from agent_project.devices.hub import DeviceHub
from agent_project.results import ToolObservation, observation

MANUAL_UPDATE = (
    "This companion is too old to update itself. On that PC, copy "
    "companion/agentic_companion.py and companion/companion_tui.py into the "
    "companion folder (~/.agentic-companion, on Windows "
    "C:\\Users\\<you>\\.agentic-companion). From that folder run "
    "`uv run agentic_companion.py install-service`, then Disconnect and "
    "Connect the device in Agentic. Leave companion.toml, pairs.json and "
    "ports-cache.json as they are."
)
_VERSION_LINE = re.compile(r'^COMPANION_VERSION = "([^"]+)"', re.MULTILINE)
_BUNDLE_FILES = ("agentic_companion.py", "companion_tui.py")


def bundled_root() -> Path:
    """The companion sources shipped with this checkout."""
    return Path(__file__).resolve().parents[3] / "companion"


def bundled_version() -> str:
    """The version string in the bundled companion."""
    text = (bundled_root() / "agentic_companion.py").read_text(encoding="utf-8")
    found = _VERSION_LINE.search(text)
    if found is None:
        return ""
    return found.group(1)


def push_update(
    hub: DeviceHub, device_id: str, gate: ConfirmationGate
) -> ToolObservation:
    """Send the bundle after one grant. An old companion is not contacted."""
    device = hub.device(device_id)
    subject = f"Update companion on {device.name}?"
    if not device.paired:
        return observation(STATUS_DENIED, "This desk is not paired.")
    if not device.can_update:
        return observation(STATUS_DENIED, MANUAL_UPDATE)
    if not gate.is_granted(UPDATE_ACTION, subject):
        return observation(
            STATUS_CONFIRMATION_REQUIRED,
            subject,
            confirm_subject=subject,
        )
    try:
        version = _send_bundle(hub, device_id)
    except (BackendError, OSError, ValueError) as error:
        gate.deny(UPDATE_ACTION, subject)
        return observation(STATUS_INVALID, str(error))
    gate.deny(UPDATE_ACTION, subject)
    hub.connect(device_id)
    return observation(STATUS_OK, f"Companion updated to {version}.")


def _send_bundle(hub: DeviceHub, device_id: str) -> str:
    version = bundled_version()
    files = [_file_record(name) for name in _BUNDLE_FILES]
    listed = [
        {"name": item["name"], "sha256": item["sha256"], "size": item["size"]}
        for item in files
    ]
    hub.send(
        device_id,
        CMD_UPDATE,
        {"op": "begin", "version": version, "files": listed},
    )
    for item in files:
        name = item["name"]
        raw = item["_bytes"]
        if not isinstance(name, str) or not isinstance(raw, bytes):
            raise ValueError("The bundled companion file is missing.")
        _send_chunks(hub, device_id, name, raw)
    hub.send(device_id, CMD_UPDATE, {"op": "finish"})
    return version


def _file_record(name: str) -> dict[str, object]:
    data = (bundled_root() / name).read_bytes()
    return {
        "name": name,
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "_bytes": data,
    }


def _send_chunks(hub: DeviceHub, device_id: str, name: str, data: bytes) -> None:
    offset = 0
    while offset < len(data):
        chunk = data[offset : offset + UPDATE_CHUNK_BYTES]
        hub.send(
            device_id,
            CMD_UPDATE,
            {
                "op": "chunk",
                "name": name,
                "offset": offset,
                "data": base64.b64encode(chunk).decode("ascii"),
            },
        )
        offset += len(chunk)
