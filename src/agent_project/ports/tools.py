"""The port tools: specs for the model and the code that runs them."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

import openai

from agent_project.confirm import ConfirmationGate
from agent_project.consts import STATUS_INVALID, STATUS_NOT_FOUND, STATUS_OK
from agent_project.devices.constants import CLASS_ACT, CLASS_DISCONNECT, CLASS_READ
from agent_project.devices.gating import GatedCall, run_gated
from agent_project.policy import PolicyState
from agent_project.ports.backends.base import PortsError
from agent_project.ports.constants import (
    EJECTED,
    NETWORK_NONE,
    NOT_EXTERNAL,
    PORT_TOOL_ACTIONS,
    PORTS_OFF_MESSAGE,
    SETTINGS_OPENED,
    TOOL_DESCRIBE_PORT_DEVICE,
    TOOL_EJECT_VOLUME,
    TOOL_LIST_DISPLAYS,
    TOOL_LIST_NETWORK,
    TOOL_LIST_PORT_DEVICES,
    TOOL_OPEN_DISPLAY_SETTINGS,
    UNKNOWN_ID,
)
from agent_project.ports.models import PortsSnapshot
from agent_project.ports.tool_args import (
    DescribePortDeviceArgs,
    EjectVolumeArgs,
    ListDisplaysArgs,
    ListNetworkInterfacesArgs,
    ListPortDevicesArgs,
    OpenDisplaySettingsArgs,
)
from agent_project.results import ToolObservation, observation

_ARGS = {
    TOOL_LIST_PORT_DEVICES: ListPortDevicesArgs,
    TOOL_DESCRIBE_PORT_DEVICE: DescribePortDeviceArgs,
    TOOL_LIST_DISPLAYS: ListDisplaysArgs,
    TOOL_LIST_NETWORK: ListNetworkInterfacesArgs,
    TOOL_EJECT_VOLUME: EjectVolumeArgs,
    TOOL_OPEN_DISPLAY_SETTINGS: OpenDisplaySettingsArgs,
}
PORT_TOOL_NAMES = frozenset(_ARGS)
_CLASSES = {
    TOOL_EJECT_VOLUME: CLASS_ACT,
    TOOL_OPEN_DISPLAY_SETTINGS: CLASS_DISCONNECT,
}
_DESCRIPTIONS = {
    TOOL_LIST_PORT_DEVICES: "List USB devices and external volumes (ids, no paths).",
    TOOL_DESCRIBE_PORT_DEVICE: "Describe one USB device or volume by id.",
    TOOL_LIST_NETWORK: (
        "List network interfaces: kind (wifi/ethernet/usb-ethernet), link, IPv4."
    ),
    TOOL_LIST_DISPLAYS: "List displays: resolution, refresh, connection, main/mirror.",
    TOOL_EJECT_VOLUME: (
        "Eject one external volume by id. Python asks the owner first."
    ),
    TOOL_OPEN_DISPLAY_SETTINGS: "Open System Settings > Displays for the owner.",
}


def port_specs() -> list[dict[str, Any]]:
    """Tool specs shown to the model only while the Ports feature is on."""
    return [
        openai.pydantic_function_tool(model, name=name, description=_DESCRIPTIONS[name])
        for name, model in _ARGS.items()
    ]


def _find(snapshot: PortsSnapshot, item_id: str) -> Any | None:
    for item in (*snapshot.usb, *snapshot.volumes):
        if item.id == item_id:
            return item
    return None


def _public(item: Any) -> dict[str, object]:
    return item.public() if hasattr(item, "public") else asdict(item)


def _run(name: str, args: Any, checks: PolicyState) -> ToolObservation:
    backend = checks.ports.backend
    if name == TOOL_OPEN_DISPLAY_SETTINGS:
        backend.open_display_settings()
        return observation(STATUS_OK, SETTINGS_OPENED)
    snapshot = backend.snapshot(force=name == TOOL_EJECT_VOLUME)
    if name == TOOL_LIST_PORT_DEVICES:
        return observation(
            STATUS_OK,
            "Ports.",
            usb=[asdict(device) for device in snapshot.usb],
            volumes=[volume.public() for volume in snapshot.volumes],
            network=[item.public() for item in snapshot.network],
            notes=list(snapshot.notes),
            simulated=snapshot.simulated,
        )
    if name == TOOL_LIST_NETWORK:
        return observation(
            STATUS_OK,
            "Network interfaces." if snapshot.network else NETWORK_NONE,
            interfaces=[item.public() for item in snapshot.network],
        )
    if name == TOOL_LIST_DISPLAYS:
        return observation(
            STATUS_OK, "Displays.", displays=[asdict(d) for d in snapshot.displays]
        )
    item = _find(snapshot, args.id)
    if item is None:
        return observation(STATUS_NOT_FOUND, UNKNOWN_ID.format(item=args.id))
    if name == TOOL_DESCRIBE_PORT_DEVICE:
        return observation(STATUS_OK, "Port item.", item=_public(item))
    backend.eject(item.bsd_name)
    return observation(STATUS_OK, EJECTED.format(name=item.name))


def _subject(name: str, args: Any, checks: PolicyState) -> str:
    if name == TOOL_OPEN_DISPLAY_SETTINGS:
        return "open display settings"
    item = _find(checks.ports.backend.snapshot(), args.id)
    return f"eject {item.name}" if item is not None else f"eject {args.id}"


def run_port_tool(
    name: str,
    arguments: str | dict[str, Any],
    gate: ConfirmationGate,
    checks: PolicyState,
) -> ToolObservation:
    """Run one port tool after the owner's permission level has decided."""
    if checks.ports is None:
        return observation(STATUS_INVALID, PORTS_OFF_MESSAGE)
    model = _ARGS[name]
    args = (
        model.model_validate(arguments)
        if isinstance(arguments, dict)
        else model.model_validate_json(arguments or "{}")
    )
    try:
        if name == TOOL_EJECT_VOLUME:
            item = _find(checks.ports.backend.snapshot(), args.id)
            if item is None or not hasattr(item, "bsd_name") or not item.ejectable:
                return observation(STATUS_NOT_FOUND, NOT_EXTERNAL)
        return run_gated(
            GatedCall(
                tool=name,
                action=PORT_TOOL_ACTIONS.get(name),
                subject=_subject(name, args, checks)
                if name in PORT_TOOL_ACTIONS
                else "",
                action_class=_CLASSES.get(name, CLASS_READ),
                trusted=False,
                level=checks.ports.level,
            ),
            gate,
            checks,
            lambda: _run(name, args, checks),
        )
    except PortsError as error:
        return observation(STATUS_NOT_FOUND, str(error))
