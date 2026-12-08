"""Turn system_profiler and diskutil data into the models. Pure functions.

Serial numbers are never read. A connector is named "USB-C / Thunderbolt" only
when the device sits on a USB 4 or Thunderbolt bus; otherwise it stays unknown.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from typing import Any

from agent_project.ports.constants import (
    BUS_USB_C_MARKERS,
    CONNECTOR_UNKNOWN,
    CONNECTOR_USB_C,
    DISPLAY_PREFIX,
    ID_DISPLAY,
    ID_USB,
    ID_VOLUME,
    MIRROR_ON,
    SPEEDS,
    YES,
)
from agent_project.ports.models import Display, UsbDevice, Volume

BYTES_PER_GB = 1_000_000_000
ID_HASH_CHARS = 6
USB_KEYS = ("SPUSBHostDataType", "SPUSBDataType")


def _text(item: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = item.get(key)
        if value:
            return str(value)
    return ""


def _strip(value: str) -> str:
    return value.removeprefix(DISPLAY_PREFIX).replace("_", " ")


def _connector(bus: str) -> str:
    upper = bus.upper()
    if any(marker in upper for marker in BUS_USB_C_MARKERS):
        return CONNECTOR_USB_C
    return CONNECTOR_UNKNOWN


def _walk(
    items: list[dict[str, Any]], bus: str
) -> Iterator[tuple[dict[str, Any], str]]:
    for item in items:
        name = _text(item, "_name")
        is_bus = "bus" in name.lower() or "USBKeyHardwareType" in item
        yield item, bus
        yield from _walk(item.get("_items", []), name if is_bus else bus)


def _usb_id(item: dict[str, Any], name: str) -> str:
    location = _text(item, "location_id", "USBKeyLocationID") or name
    digest = hashlib.sha1(location.encode()).hexdigest()[:ID_HASH_CHARS]
    return f"{ID_USB}{digest}"


def parse_usb(profile: dict[str, Any]) -> list[UsbDevice]:
    """USB devices from either system_profiler layout; buses are skipped."""
    devices: list[UsbDevice] = []
    for key in USB_KEYS:
        for item, bus in _walk(profile.get(key, []), ""):
            name = _text(item, "_name")
            if not name or "USBKeyHardwareType" in item or name.lower().endswith("bus"):
                continue
            speed = _text(item, "device_speed", "USBDeviceKeyLinkSpeed")
            devices.append(
                UsbDevice(
                    id=_usb_id(item, name),
                    name=name,
                    vendor=_text(
                        item, "manufacturer", "USBDeviceKeyVendorName", "vendor_id"
                    ),
                    speed=SPEEDS.get(speed, speed),
                    bus=bus,
                    connector=_connector(bus),
                    power=_text(item, "bus_power", "USBDeviceKeyPowerAllocation"),
                )
            )
    return devices


def parse_displays(profile: dict[str, Any]) -> list[Display]:
    """Displays attached to any GPU entry."""
    displays: list[Display] = []
    for gpu in profile.get("SPDisplaysDataType", []):
        for panel in gpu.get("spdisplays_ndrvs", []):
            display_id = _text(panel, "_spdisplays_displayID") or len(displays) + 1
            mode = _text(panel, "_spdisplays_resolution")
            size, _, rate = mode.partition("@")
            displays.append(
                Display(
                    id=f"{ID_DISPLAY}{display_id}",
                    name=_text(panel, "_name"),
                    resolution=size.strip(),
                    refresh=rate.strip(),
                    connection=_strip(_text(panel, "spdisplays_connection_type")),
                    main=panel.get("spdisplays_main") == YES,
                    mirrored=panel.get("spdisplays_mirror") == MIRROR_ON,
                    online=panel.get("spdisplays_online", YES) == YES,
                )
            )
    return displays


def parse_volumes(infos: list[dict[str, Any]]) -> list[Volume]:
    """External volumes from `diskutil info -plist` dictionaries."""
    volumes: list[Volume] = []
    for info in infos:
        bsd = _text(info, "DeviceIdentifier")
        if not bsd or info.get("Internal", True):
            continue
        volumes.append(
            Volume(
                id=f"{ID_VOLUME}{bsd}",
                name=_text(info, "VolumeName", "MediaName") or bsd,
                size_gb=round(float(info.get("TotalSize", 0)) / BYTES_PER_GB, 1),
                protocol=_text(info, "BusProtocol"),
                mounted=bool(_text(info, "MountPoint")),
                ejectable=bool(info.get("Ejectable", info.get("RemovableMedia"))),
                bsd_name=bsd,
            )
        )
    return volumes
