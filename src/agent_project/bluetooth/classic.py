"""Paired classic Bluetooth devices from system_profiler. Read-only."""

from __future__ import annotations

import json
import subprocess
from typing import Any

from agent_project.bluetooth.models import ClassicDevice

SP_BLUETOOTH = "SPBluetoothDataType"
TIMEOUT_S = 8.0
CONNECTED_KEY = "device_connected"
NOT_CONNECTED_KEY = "device_not_connected"
MINOR_TYPE_KEY = "device_minorType"


def parse_classic(profile: dict[str, Any]) -> list[ClassicDevice]:
    """Names and kinds only; addresses and firmware are dropped here."""
    devices: list[ClassicDevice] = []
    for controller in profile.get(SP_BLUETOOTH, []):
        for key, connected in ((CONNECTED_KEY, True), (NOT_CONNECTED_KEY, False)):
            for entry in controller.get(key, []):
                for name, info in entry.items():
                    devices.append(
                        ClassicDevice(name, info.get(MINOR_TYPE_KEY, ""), connected)
                    )
    return devices


def read_classic() -> list[ClassicDevice]:
    """Ask the system; an unreadable answer is an empty list."""
    try:
        done = subprocess.run(
            ["system_profiler", "-json", SP_BLUETOOTH],
            capture_output=True,
            timeout=TIMEOUT_S,
            check=False,
        )
        return parse_classic(json.loads(done.stdout))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
