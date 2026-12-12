"""Argument models of the device tools."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from agent_project.devices.constants import (
    DISCOVER_DEFAULT_S,
    DISCOVER_MAX_S,
    MAX_ARGS_JSON_CHARS,
    PAIR_CODE_PATTERN,
    WRITE_FILE_MAX,
)

DEVICE_ID = Field(min_length=1, max_length=32, description="Id from list_devices.")


class ListDevicesArgs(BaseModel):
    """List the devices the desk knows."""


class DiscoverDevicesArgs(BaseModel):
    """Look for companion devices on the local network."""

    timeout_s: int = Field(
        default=int(DISCOVER_DEFAULT_S), ge=1, le=int(DISCOVER_MAX_S)
    )


class PairDeviceArgs(BaseModel):
    """Pair with a device using the six digits it shows."""

    device_id: str = DEVICE_ID
    code: str = Field(pattern=PAIR_CODE_PATTERN, description="Six-digit code.")


class DeviceInfoArgs(BaseModel):
    """Ask a paired device about itself."""

    device_id: str = DEVICE_ID


class SendToDeviceArgs(BaseModel):
    """Send one whitelisted command to a paired device."""

    device_id: str = DEVICE_ID
    command: Literal[
        "ping",
        "info",
        "notify",
        "show_text",
        "clipboard_get",
        "clipboard_set",
        "list_skills",
        "run_skill",
        "call_tool",
    ]
    args_json: str = Field(
        default="{}",
        max_length=MAX_ARGS_JSON_CHARS,
        description=(
            'JSON object. notify: {"title","text"}; show_text: {"text"}; '
            'clipboard_set: {"text"}; run_skill: {"name"}; '
            'call_tool: {"name", "args": {param: value}}.'
        ),
    )


class ConnectDeviceArgs(BaseModel):
    """Open a hello with the stored key and refresh what the device allows."""

    device_id: str = DEVICE_ID


class DeviceToolsArgs(BaseModel):
    """List the tools, local tools and paths a paired device allows."""

    device_id: str = DEVICE_ID


class DevicePortsArgs(BaseModel):
    """List, describe, or call a serial port on a paired device. Nothing is saved."""

    device_id: str = DEVICE_ID
    op: Literal["list", "describe", "call", "man"]
    port: str | None = Field(default=None, max_length=200)
    command: str | None = Field(default=None, max_length=64)
    args_json: str = Field(
        default="{}",
        max_length=MAX_ARGS_JSON_CHARS,
        description='JSON object of command arguments, for example {"text": "_"}.',
    )


class DeviceFilesArgs(BaseModel):
    """List, read, or change one path the device already allows. Nothing is saved."""

    device_id: str = DEVICE_ID
    op: Literal["list_dir", "read_file", "write_file", "mkdir", "move", "delete"]
    path: str = Field(min_length=1, max_length=500)
    offset: int = Field(default=0, ge=0)
    limit: int | None = Field(default=None, ge=0)
    text: str | None = Field(default=None, max_length=WRITE_FILE_MAX)
    overwrite: bool = False
    to: str | None = Field(default=None, max_length=500)


class DisconnectDeviceArgs(BaseModel):
    """Drop the live connection to a device. The pairing stays."""

    device_id: str = DEVICE_ID


class ForgetDeviceArgs(BaseModel):
    """Remove a device and its pairing key."""

    device_id: str = DEVICE_ID
