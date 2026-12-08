"""Linux and Windows: optional libraries, honest about what is missing."""

from __future__ import annotations

from importlib import import_module
from typing import Any

from agent_project.ports.backends.base import PortsError
from agent_project.ports.constants import (
    ID_DISPLAY,
    ID_USB,
    ID_VOLUME,
    NOT_AVAILABLE,
    NOTE_PSUTIL,
    NOTE_PYUSB,
    NOTE_SCREENINFO,
)
from agent_project.ports.models import Display, PortsSnapshot, UsbDevice, Volume

BYTES_PER_GB = 1_000_000_000
REMOVABLE_OPTION = "removable"
CDROM_OPTION = "cdrom"


def _optional(module: str) -> Any | None:
    try:
        return import_module(module)
    except ImportError:
        return None


class FallbackPortsBackend:
    """Lists what pyusb, psutil and screeninfo can see; no eject, no settings."""

    def snapshot(self, *, force: bool = False) -> PortsSnapshot:
        notes: list[str] = []
        return PortsSnapshot(
            usb=tuple(self._usb(notes)),
            displays=tuple(self._displays(notes)),
            volumes=tuple(self._volumes(notes)),
            notes=tuple(notes),
        )

    @staticmethod
    def _usb(notes: list[str]) -> list[UsbDevice]:
        usb_core = _optional("usb.core")
        if usb_core is None:
            notes.append(NOTE_PYUSB)
            return []
        try:
            found = list(usb_core.find(find_all=True))
        except Exception:  # noqa: BLE001 - libusb raises its own error types
            notes.append(NOT_AVAILABLE)
            return []
        return [
            UsbDevice(
                id=f"{ID_USB}{device.bus}-{device.address}",
                name=f"{device.idVendor:04x}:{device.idProduct:04x}",
                vendor=f"{device.idVendor:04x}",
                speed="",
                bus=str(device.bus),
                connector="unknown",
                power="",
            )
            for device in found
        ]

    @staticmethod
    def _displays(notes: list[str]) -> list[Display]:
        screeninfo = _optional("screeninfo")
        if screeninfo is None:
            notes.append(NOTE_SCREENINFO)
            return []
        try:
            monitors = screeninfo.get_monitors()
        except Exception:  # noqa: BLE001 - screeninfo raises per-platform errors
            notes.append(NOT_AVAILABLE)
            return []
        return [
            Display(
                id=f"{ID_DISPLAY}{index + 1}",
                name=monitor.name or f"Display {index + 1}",
                resolution=f"{monitor.width} x {monitor.height}",
                refresh="",
                connection="",
                main=bool(monitor.is_primary),
                mirrored=False,
                online=True,
            )
            for index, monitor in enumerate(monitors)
        ]

    @staticmethod
    def _volumes(notes: list[str]) -> list[Volume]:
        psutil = _optional("psutil")
        if psutil is None:
            notes.append(NOTE_PSUTIL)
            return []
        volumes: list[Volume] = []
        for part in psutil.disk_partitions(all=False):
            if REMOVABLE_OPTION not in part.opts or CDROM_OPTION in part.opts:
                continue
            volumes.append(
                Volume(
                    id=f"{ID_VOLUME}{len(volumes) + 1}",
                    name=part.mountpoint.rstrip("/\\").rsplit("/", 1)[-1]
                    or part.device,
                    size_gb=0.0,
                    protocol=part.fstype,
                    mounted=True,
                    ejectable=False,
                )
            )
        return volumes

    def eject(self, bsd_name: str) -> None:
        raise PortsError(NOT_AVAILABLE)

    def open_display_settings(self) -> None:
        raise PortsError(NOT_AVAILABLE)
