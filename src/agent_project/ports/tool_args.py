"""Argument models of the port tools."""

from __future__ import annotations

from pydantic import BaseModel, Field

ITEM_ID = Field(min_length=1, max_length=32, description="Id from list_port_devices.")


class ListPortDevicesArgs(BaseModel):
    """List USB devices and external volumes."""


class DescribePortDeviceArgs(BaseModel):
    """Describe one USB device or volume."""

    id: str = ITEM_ID


class ListDisplaysArgs(BaseModel):
    """List the connected displays."""


class ListNetworkInterfacesArgs(BaseModel):
    """List the network interfaces and their addresses."""


class EjectVolumeArgs(BaseModel):
    """Eject one external volume."""

    id: str = ITEM_ID


class OpenDisplaySettingsArgs(BaseModel):
    """Open the system display settings."""
