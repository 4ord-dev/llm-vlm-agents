"""macOS backend: system_profiler and diskutil, argv lists only, cached."""

from __future__ import annotations

import json
import os
import plistlib
import re
import subprocess
import threading
import time
from typing import Any

from agent_project.ports.backends.base import PortsError
from agent_project.ports.constants import (
    BSD_PATTERN,
    C_LOCALE,
    CACHE_TTL_S,
    COMMAND_TIMEOUT_S,
    DISPLAY_SETTINGS_URL,
    EJECT_FAILED,
    IFCONFIG,
    IPCONFIG,
    NETWORKSETUP,
    NOT_EXTERNAL,
    NOTE_COMMAND_FAILED,
    SP_DISPLAYS,
    SP_USB,
    SP_USB_HOST,
)
from agent_project.ports.models import NetworkInterface, PortsSnapshot
from agent_project.ports.parsing import (
    link_network,
    parse_displays,
    parse_hardware_ports,
    parse_ifconfig,
    parse_usb,
    parse_volumes,
    reclassify_usb,
)

_BSD = re.compile(BSD_PATTERN)
_INTERFACE = re.compile(r"^en\d+$")


def _run(argv: list[str]) -> bytes:
    done = subprocess.run(
        argv,
        capture_output=True,
        timeout=COMMAND_TIMEOUT_S,
        check=False,
        env={**os.environ, **C_LOCALE},
    )
    if done.returncode != 0:
        raise PortsError(done.stderr.decode(errors="replace").strip() or argv[0])
    return done.stdout


def _ipv4(interface: str) -> str:
    try:
        return _run([IPCONFIG, "getifaddr", interface]).decode().strip()
    except (PortsError, OSError, subprocess.TimeoutExpired):
        return ""


def _profile(data_type: str) -> dict[str, Any]:
    return json.loads(_run(["system_profiler", "-json", data_type]))


def _disk_identifiers(listing: dict[str, Any]) -> list[str]:
    found: list[str] = []
    for disk in listing.get("AllDisksAndPartitions", []):
        found.append(disk["DeviceIdentifier"])
        found.extend(part["DeviceIdentifier"] for part in disk.get("Partitions", []))
    return found


class MacPortsBackend:
    """Reads the ports with system tools; a snapshot is reused for ten seconds."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cached: PortsSnapshot | None = None
        self._taken_at = 0.0

    def snapshot(self, *, force: bool = False) -> PortsSnapshot:
        with self._lock:
            fresh = time.monotonic() - self._taken_at < CACHE_TTL_S
            if self._cached is not None and fresh and not force:
                return self._cached
            self._cached = self._read()
            self._taken_at = time.monotonic()
            return self._cached

    def _read(self) -> PortsSnapshot:
        notes: list[str] = []
        usb = self._try(self._usb, "USB", notes, {})
        displays = self._try(
            lambda: parse_displays(_profile(SP_DISPLAYS)), "Displays", notes, []
        )
        volumes = self._try(self._volumes, "Volumes", notes, [])
        network = self._try(self._network, "Network", notes, [])
        devices = parse_usb(usb) if isinstance(usb, dict) else []
        devices = reclassify_usb(devices, [interface.port for interface in network])
        return PortsSnapshot(
            usb=tuple(devices),
            displays=tuple(displays),
            volumes=tuple(volumes),
            network=tuple(link_network(network, devices)),
            notes=tuple(notes),
        )

    @staticmethod
    def _network() -> list[NetworkInterface]:
        ports = parse_hardware_ports(
            _run([NETWORKSETUP, "-listallhardwareports"]).decode(errors="replace")
        )
        found: list[NetworkInterface] = []
        for port, device in ports:
            if not _INTERFACE.match(device):
                continue
            try:
                shown = _run([IFCONFIG, device]).decode(errors="replace")
            except (PortsError, OSError, subprocess.TimeoutExpired):
                continue
            active, mac = parse_ifconfig(shown)
            found.append(
                NetworkInterface(
                    id="",
                    name=device,
                    port=port,
                    kind="",
                    active=active,
                    ipv4=_ipv4(device) if active else "",
                    mac=mac,
                )
            )
        return found

    @staticmethod
    def _try(read, what: str, notes: list[str], empty):
        try:
            return read()
        except (PortsError, OSError, ValueError, subprocess.TimeoutExpired):
            notes.append(NOTE_COMMAND_FAILED.format(what=what))
            return empty

    @staticmethod
    def _usb() -> dict[str, Any]:
        host = _profile(SP_USB_HOST)
        if parse_usb(host):
            return host
        return _profile(SP_USB)

    @staticmethod
    def _volumes():
        listing = plistlib.loads(_run(["diskutil", "list", "-plist", "external"]))
        infos = [
            plistlib.loads(_run(["diskutil", "info", "-plist", identifier]))
            for identifier in _disk_identifiers(listing)
        ]
        return parse_volumes(infos)

    def eject(self, bsd_name: str) -> None:
        listed = {v.bsd_name for v in self.snapshot(force=True).volumes}
        if not _BSD.match(bsd_name) or bsd_name not in listed:
            raise PortsError(NOT_EXTERNAL)
        try:
            _run(["diskutil", "eject", bsd_name])
        except (PortsError, OSError, subprocess.TimeoutExpired) as error:
            raise PortsError(EJECT_FAILED.format(reason=error)) from error
        self._taken_at = 0.0

    def open_display_settings(self) -> None:
        _run(["open", DISPLAY_SETTINGS_URL])
