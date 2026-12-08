"""macOS backend: system_profiler and diskutil, argv lists only, cached."""

from __future__ import annotations

import json
import plistlib
import re
import subprocess
import threading
import time
from typing import Any

from agent_project.ports.backends.base import PortsError
from agent_project.ports.constants import (
    BSD_PATTERN,
    CACHE_TTL_S,
    COMMAND_TIMEOUT_S,
    DISPLAY_SETTINGS_URL,
    EJECT_FAILED,
    NOT_EXTERNAL,
    NOTE_COMMAND_FAILED,
    SP_DISPLAYS,
    SP_USB,
    SP_USB_HOST,
)
from agent_project.ports.models import PortsSnapshot
from agent_project.ports.parsing import parse_displays, parse_usb, parse_volumes

_BSD = re.compile(BSD_PATTERN)


def _run(argv: list[str]) -> bytes:
    done = subprocess.run(
        argv, capture_output=True, timeout=COMMAND_TIMEOUT_S, check=False
    )
    if done.returncode != 0:
        raise PortsError(done.stderr.decode(errors="replace").strip() or argv[0])
    return done.stdout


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
        return PortsSnapshot(
            usb=tuple(parse_usb(usb) if isinstance(usb, dict) else ()),
            displays=tuple(displays),
            volumes=tuple(volumes),
            notes=tuple(notes),
        )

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
