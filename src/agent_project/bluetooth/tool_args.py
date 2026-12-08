"""Argument models of the Bluetooth tools."""

from __future__ import annotations

from pydantic import BaseModel, Field

from agent_project.bluetooth.constants import (
    MAX_WRITE_BYTES,
    SCAN_DEFAULT_S,
    SCAN_MAX_S,
)

DEVICE_ID = Field(min_length=1, max_length=32, description="Id from bt_scan.")
CHARACTERISTIC = Field(
    min_length=4, max_length=36, description="Characteristic UUID or 4-digit short."
)


class BtScanArgs(BaseModel):
    """Listen for nearby Bluetooth LE devices."""

    timeout_s: int = Field(default=SCAN_DEFAULT_S, ge=1, le=SCAN_MAX_S)


class BtListKnownArgs(BaseModel):
    """List known and paired devices."""


class BtConnectArgs(BaseModel):
    """Connect to a device from the last scan."""

    id: str = DEVICE_ID


class BtReadArgs(BaseModel):
    """Read one characteristic."""

    id: str = DEVICE_ID
    characteristic: str = CHARACTERISTIC


class BtWriteArgs(BaseModel):
    """Write bytes to one characteristic."""

    id: str = DEVICE_ID
    characteristic: str = CHARACTERISTIC
    value: str = Field(
        min_length=2,
        max_length=MAX_WRITE_BYTES * 2,
        description="Hex bytes, for example 01.",
    )


class BtDisconnectArgs(BaseModel):
    """Disconnect a device."""

    id: str = DEVICE_ID


class BtForgetArgs(BaseModel):
    """Forget a device in the local registry."""

    id: str = DEVICE_ID
