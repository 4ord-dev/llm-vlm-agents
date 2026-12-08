"""Fixture-driven backend: deterministic, touches no hardware."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from agent_project.ports.backends.base import PortsError
from agent_project.ports.constants import (
    KEY_VOLUMES,
    SP_USB,
    SP_USB_HOST,
    UNKNOWN_ID,
)
from agent_project.ports.models import PortsSnapshot
from agent_project.ports.parsing import parse_displays, parse_usb, parse_volumes


class MockPortsBackend:
    """Reads one fixture file; eject unmounts the volume in memory."""

    def __init__(self, fixture: Path) -> None:
        raw = json.loads(fixture.read_text(encoding="utf-8"))
        usb = {key: raw[key] for key in (SP_USB_HOST, SP_USB) if key in raw}
        self._snapshot = PortsSnapshot(
            usb=tuple(parse_usb(usb)),
            displays=tuple(parse_displays(raw)),
            volumes=tuple(parse_volumes(raw.get(KEY_VOLUMES, []))),
            simulated=True,
        )
        self.ejected: list[str] = []
        self.settings_opened = 0

    def snapshot(self, *, force: bool = False) -> PortsSnapshot:
        return self._snapshot

    def eject(self, bsd_name: str) -> None:
        known = {volume.bsd_name for volume in self._snapshot.volumes}
        if bsd_name not in known:
            raise PortsError(UNKNOWN_ID.format(item=bsd_name))
        self.ejected.append(bsd_name)
        self._snapshot = replace(
            self._snapshot,
            volumes=tuple(v for v in self._snapshot.volumes if v.bsd_name != bsd_name),
        )

    def open_display_settings(self) -> None:
        self.settings_opened += 1
