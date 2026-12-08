"""One merged view of every Bluetooth device, whatever side the system lists it on.

macOS lists the LE side of a pair of headphones as `LE_<name>` and the classic
side as `<name>`, and flips between them. Both collapse into one `BtDevice`.
`system_connected` is the operating system's word; `app_link` only says that
this app holds a GATT client. A device counts as connected if either is true.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from agent_project.bluetooth.constants import (
    KIND_CLASSIC,
    KIND_LE,
    LE_NAME_PREFIXES,
)
from agent_project.bluetooth.models import BleDevice, ClassicDevice


def normalise_name(name: str) -> str:
    """Strip the `LE_`/`LE-` prefix macOS puts on the LE side and trim."""
    trimmed = name.strip()
    for prefix in LE_NAME_PREFIXES:
        if trimmed.upper().startswith(prefix):
            return trimmed[len(prefix) :].strip()
    return trimmed


@dataclass(frozen=True)
class BtDevice:
    """One physical device; `ids` are the LE ids the GATT tools accept."""

    name: str
    kinds: frozenset[str] = frozenset()
    system_connected: bool = False
    app_link: bool = False
    paired: bool = False
    rssi: int | None = None
    battery: int | None = None
    minor_type: str = ""
    ids: tuple[str, ...] = ()
    vendor_id: str = ""
    product_id: str = ""
    simulated: bool = False
    remembered: bool = False
    seen: bool = False

    @property
    def connected(self) -> bool:
        return self.system_connected or self.app_link

    @property
    def le_id(self) -> str:
        return self.ids[0] if self.ids else ""

    def public(self) -> dict[str, object]:
        """What the model sees: no addresses, state words that cannot be confused."""
        return {
            "name": self.name or "(unnamed)",
            "id": self.le_id,
            "kinds": sorted(self.kinds),
            "system_connected": self.system_connected,
            "app_link": self.app_link,
            "paired": self.paired,
            "rssi": self.rssi,
            "battery_percent": self.battery,
            "type": self.minor_type,
            "simulated": self.simulated,
        }


def _compatible(left: str, right: str) -> bool:
    return not left or not right or left == right


def _merge_into(groups: list[dict], key: str, vendor: str, product: str) -> dict:
    for group in groups:
        same = group["key"] == key
        if same and _compatible(group["vendor"], vendor):
            if _compatible(group["product"], product):
                group["vendor"] = group["vendor"] or vendor
                group["product"] = group["product"] or product
                return group
    group = {
        "key": key,
        "vendor": vendor,
        "product": product,
        "name": "",
        "kinds": set(),
        "system": False,
        "link": False,
        "paired": False,
        "rssi": None,
        "battery": None,
        "minor": "",
        "ids": [],
        "sim": False,
        "remembered": False,
        "seen": False,
    }
    groups.append(group)
    return group


def merge_devices(
    classic: Iterable[ClassicDevice],
    known: Iterable[BleDevice],
    nearby: Iterable[BleDevice],
    linked_ids: set[str],
) -> list[BtDevice]:
    """Collapse profiler entries, remembered LE devices and scan results."""
    groups: list[dict] = []
    for entry in classic:
        key = normalise_name(entry.name).lower()
        group = _merge_into(groups, key, entry.vendor_id, entry.product_id)
        group["name"] = group["name"] or normalise_name(entry.name)
        is_le = normalise_name(entry.name) != entry.name.strip()
        group["kinds"].add(KIND_LE if is_le else KIND_CLASSIC)
        group["system"] = group["system"] or entry.connected
        group["paired"] = True
        group["minor"] = group["minor"] or entry.kind
        if entry.battery is not None:
            group["battery"] = entry.battery
    for device, was_known in [(d, True) for d in known] + [(d, False) for d in nearby]:
        label = normalise_name(device.name)
        key = label.lower() or f"unnamed:{device.id}"
        group = _merge_into(groups, key, "", "")
        group["name"] = group["name"] or label
        group["kinds"].add(KIND_LE)
        group["sim"] = group["sim"] or device.simulated
        if device.id not in group["ids"]:
            group["ids"].append(device.id)
        group["link"] = group["link"] or device.id in linked_ids
        group["remembered"] = group["remembered"] or was_known
        if not was_known:
            group["seen"] = True
            group["rssi"] = device.rssi
    return [
        BtDevice(
            name=g["name"],
            kinds=frozenset(g["kinds"]),
            system_connected=g["system"],
            app_link=g["link"],
            paired=g["paired"],
            rssi=g["rssi"],
            battery=g["battery"],
            minor_type=g["minor"],
            ids=tuple(g["ids"]),
            vendor_id=g["vendor"],
            product_id=g["product"],
            simulated=g["sim"],
            remembered=g["remembered"],
            seen=g["seen"],
        )
        for g in groups
    ]


@dataclass(frozen=True)
class BtView:
    """The three sections of the Bluetooth page and what the model is told."""

    connected: tuple[BtDevice, ...]
    known: tuple[BtDevice, ...]
    nearby: tuple[BtDevice, ...]
    unnamed: tuple[BtDevice, ...]


def group_devices(devices: Iterable[BtDevice]) -> BtView:
    """Connected, Known (paired or remembered), Nearby; unnamed ones are apart."""
    connected: list[BtDevice] = []
    known: list[BtDevice] = []
    nearby: list[BtDevice] = []
    unnamed: list[BtDevice] = []
    for device in devices:
        if device.connected:
            connected.append(device)
        elif device.paired or device.remembered:
            known.append(device)
        elif not device.name:
            unnamed.append(device)
        elif device.seen:
            nearby.append(device)
    nearby.sort(
        key=lambda item: item.rssi if item.rssi is not None else -999, reverse=True
    )
    unnamed.sort(
        key=lambda item: item.rssi if item.rssi is not None else -999, reverse=True
    )
    return BtView(tuple(connected), tuple(known), tuple(nearby), tuple(unnamed))
