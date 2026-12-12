"""Which setting and optional packages each locked rail section needs."""

from __future__ import annotations

from dataclasses import dataclass
from importlib.util import find_spec

from agent_project.bluetooth.constants import NOT_INSTALLED as BLUETOOTH_MISSING
from agent_project.consts import (
    GUI_DEVICES_EXTRA_MISSING,
    GUI_ENABLED_TOAST,
    GUI_RAIL_BLUETOOTH_TIP,
    GUI_RAIL_DEVICES_TIP,
    GUI_RAIL_PORTS_TIP,
    SECTION_BLUETOOTH,
    SECTION_DEVICES,
    SECTION_PORTS,
)
from agent_project.ports.constants import NOTE_PYUSB as PORTS_MISSING


@dataclass(frozen=True)
class SectionFeature:
    """The settings flag, the packages and the texts of one switchable section."""

    setting: str
    modules: tuple[str, ...]
    missing_hint: str
    label: str

    def toast(self) -> str:
        """The message after Enable: the install hint when a package is absent."""
        if all(find_spec(name) is not None for name in self.modules):
            return GUI_ENABLED_TOAST.format(label=self.label)
        return self.missing_hint


SECTION_FEATURES = {
    SECTION_DEVICES: SectionFeature(
        "feature_devices",
        ("websockets", "zeroconf"),
        GUI_DEVICES_EXTRA_MISSING,
        GUI_RAIL_DEVICES_TIP,
    ),
    SECTION_PORTS: SectionFeature(
        "feature_ports",
        ("psutil", "usb", "screeninfo"),
        PORTS_MISSING,
        GUI_RAIL_PORTS_TIP,
    ),
    SECTION_BLUETOOTH: SectionFeature(
        "feature_bluetooth",
        ("bleak",),
        BLUETOOTH_MISSING,
        GUI_RAIL_BLUETOOTH_TIP,
    ),
}
