"""Agent-facing device paths: /device/<id>/<companion path>."""

from __future__ import annotations

from dataclasses import dataclass

KIND_LIST = "list"
KIND_RESERVED = "reserved"
KIND_COMPANION = "companion"
KIND_ERROR = "error"
_RESERVED_HEADS = frozenset({"port", "bluetooth"})
_DEVICE_HEAD = "device"
_NEEDS_PREFIX = "Paths on a device start with /device/<id>/."
_OTHER_DEVICE = "That path names another device."
_NAME_A_PORT = "Name a port."
_PORT_HEAD = "port"


@dataclass(frozen=True)
class DevicePath:
    """How one agent path should be handled."""

    kind: str
    companion: str = ""
    message: str = ""


def show_path(device_id: str, companion_path: str) -> str:
    """Companion path `/home` shown to the agent as `/device/<id>/home`."""
    suffix = companion_path if companion_path.startswith("/") else f"/{companion_path}"
    if suffix == "/":
        return f"/device/{device_id}"
    return f"/device/{device_id}{suffix}"


def interpret_device_path(path: str, device_id: str, device_name: str) -> DevicePath:
    """Strip `/device/<id or name>/`, or say the path is reserved or someone else's."""
    parts = _parts(path)
    if not parts:
        return DevicePath(KIND_ERROR, message=_NEEDS_PREFIX)
    head = parts[0].casefold()
    if head in _RESERVED_HEADS:
        return DevicePath(KIND_RESERVED, message="reserved, empty")
    if head != _DEVICE_HEAD:
        return DevicePath(KIND_ERROR, message=_NEEDS_PREFIX)
    if len(parts) == 1:
        return DevicePath(KIND_LIST)
    token = parts[1]
    if token != device_id and token != device_name:
        return DevicePath(KIND_ERROR, message="That path names another device.")
    rest = parts[2:]
    companion = "/" + "/".join(rest) if rest else "/"
    return DevicePath(KIND_COMPANION, companion=companion)


def port_name(path_or_name: str, device_id: str, device_name: str) -> str:
    """`COM3`, `/port/COM3`, or `/device/<id or name>/port/COM3`."""
    text = str(path_or_name).strip()
    if not text:
        raise ValueError(_NAME_A_PORT)
    if "/" not in text and "\\" not in text:
        return text
    parts = _parts(text)
    if len(parts) == 2 and parts[0].casefold() == _PORT_HEAD:
        return parts[1]
    headed = (
        len(parts) == 4
        and parts[0].casefold() == _DEVICE_HEAD
        and parts[2].casefold() == _PORT_HEAD
    )
    if not headed:
        raise ValueError(_NAME_A_PORT)
    if parts[1] != device_id and parts[1] != device_name:
        raise ValueError(_OTHER_DEVICE)
    return parts[3]


def _parts(path: str) -> list[str]:
    text = str(path).strip().replace("\\", "/")
    if not text.startswith("/"):
        text = "/" + text
    return [part for part in text.split("/") if part not in ("", ".")]
