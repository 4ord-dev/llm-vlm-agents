"""Turn system_profiler and diskutil data into the models. Pure functions.

Serial numbers are never read. A connector is named "USB-C / Thunderbolt" only
when the device sits on a USB 4 or Thunderbolt bus; otherwise it stays unknown.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from dataclasses import replace
from typing import Any

from agent_project.ports.classify import classify_interface, classify_usb
from agent_project.ports.constants import (
    BUS_USB_C_MARKERS,
    CONNECTOR_UNKNOWN,
    CONNECTOR_USB_C,
    DEVICE_PREFIX,
    DISPLAY_PREFIX,
    HARDWARE_PORT_PREFIX,
    ID_DISPLAY,
    ID_NET,
    ID_USB,
    ID_VOLUME,
    KIND_PHONE,
    MIRROR_ON,
    NET_USB_ETHERNET,
    PHONE_HINT,
    SPEEDS,
    YES,
)
from agent_project.ports.models import Display, NetworkInterface, UsbDevice, Volume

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


def _is_bus(item: dict[str, Any]) -> bool:
    """Host layout: buses carry a Driver; every device has USBKeyHardwareType too."""
    name = _text(item, "_name")
    if name.lower().endswith("bus"):
        return True
    return "Driver" in item and item.get("USBKeyHardwareType") == "Built-in"


def _hex_id(value: str) -> str:
    """`0x05ac (Apple Inc.)` -> `0x05ac`."""
    token = value.split()[0].lower() if value.split() else ""
    return token if token.startswith("0x") else ""


def _walk(
    items: list[dict[str, Any]], bus: str
) -> Iterator[tuple[dict[str, Any], str]]:
    for item in items:
        name = _text(item, "_name")
        is_bus = _is_bus(item)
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
            if not name or _is_bus(item):
                continue
            vendor_id = _hex_id(_text(item, "USBDeviceKeyVendorID", "vendor_id"))
            kind = classify_usb(name, vendor_id)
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
                    vendor_id=vendor_id,
                    product_id=_hex_id(
                        _text(item, "USBDeviceKeyProductID", "product_id")
                    ),
                    kind=kind,
                    hint=PHONE_HINT if kind == KIND_PHONE else "",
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


def parse_hardware_ports(text: str) -> list[tuple[str, str]]:
    """(hardware port, device) pairs from `networksetup -listallhardwareports`."""
    pairs: list[tuple[str, str]] = []
    port = ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith(HARDWARE_PORT_PREFIX):
            port = line.removeprefix(HARDWARE_PORT_PREFIX).strip()
        elif line.startswith(DEVICE_PREFIX) and port:
            pairs.append((port, line.removeprefix(DEVICE_PREFIX).strip()))
            port = ""
    return pairs


def parse_ifconfig(text: str) -> tuple[bool, str]:
    """(link active, MAC address) from `ifconfig <if>` run with the C locale."""
    active = False
    mac = ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("status:"):
            active = line.split(":", 1)[1].strip() == "active"
        elif line.startswith("ether "):
            mac = line.split()[1]
    return active, mac


def link_network(
    interfaces: list[NetworkInterface], usb: list[UsbDevice]
) -> list[NetworkInterface]:
    """Classify each interface and tie usb-ethernet ones to their USB device."""
    names = {device.name: device for device in usb}
    linked: list[NetworkInterface] = []
    for interface in interfaces:
        kind = classify_interface(interface.port, list(names))
        device = names.get(interface.port)
        linked.append(
            replace(
                interface,
                id=f"{ID_NET}{interface.name}",
                kind=kind,
                usb_id=device.id if device and kind == NET_USB_ETHERNET else "",
            )
        )
    return linked


def reclassify_usb(usb: list[UsbDevice], port_names: list[str]) -> list[UsbDevice]:
    """Second pass once the hardware port names are known (LAN adapters)."""
    refined: list[UsbDevice] = []
    for device in usb:
        kind = classify_usb(device.name, device.vendor_id, port_names)
        refined.append(
            replace(device, kind=kind, hint=PHONE_HINT if kind == KIND_PHONE else "")
        )
    return refined
