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
VENDOR_KEY = "device_vendorID"
PRODUCT_KEY = "device_productID"
BATTERY_PREFIX = "device_batteryLevel"


def _battery(info: dict[str, Any]) -> int | None:
    """The lowest `device_batteryLevel*` percentage, when the device reports any."""
    levels: list[int] = []
    for key, value in info.items():
        digits = str(value).strip().rstrip("%")
        if key.startswith(BATTERY_PREFIX) and digits.isdigit():
            levels.append(int(digits))
    return min(levels) if levels else None


def parse_classic(profile: dict[str, Any]) -> list[ClassicDevice]:
    """Names and kinds only; addresses and firmware are dropped here."""
    devices: list[ClassicDevice] = []
    for controller in profile.get(SP_BLUETOOTH, []):
        for key, connected in ((CONNECTED_KEY, True), (NOT_CONNECTED_KEY, False)):
            for entry in controller.get(key, []):
                for name, info in entry.items():
                    devices.append(
                        ClassicDevice(
                            name,
                            info.get(MINOR_TYPE_KEY, ""),
                            connected,
                            str(info.get(VENDOR_KEY, "")).lower(),
                            str(info.get(PRODUCT_KEY, "")).lower(),
                            _battery(info),
                        )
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
