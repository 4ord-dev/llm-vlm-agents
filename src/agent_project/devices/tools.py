"""The device tools: specs for the model and the code that runs them."""

from __future__ import annotations

import json
from typing import Any

import openai

from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    STATUS_DENIED,
    STATUS_INVALID,
    STATUS_NOT_FOUND,
    STATUS_OK,
)
from agent_project.devices.backends.base import BackendError
from agent_project.devices.constants import (
    BAD_ARGS_JSON,
    CLASS_DISCONNECT,
    CLASS_FORGET,
    CLASS_PAIR,
    CLASS_READ,
    CMD_LIST_DIR,
    CMD_LIST_PATHS,
    CMD_LIST_TOOLS,
    CMD_READ_FILE,
    COMMAND_CLASSES,
    DEVICE_TOOL_ACTIONS,
    DEVICES_OFF_MESSAGE,
    DISCOVER_MAX_S,
    PREVIEW_CHARS,
    TOOL_CONNECT_DEVICE,
    TOOL_DEVICE_FILES,
    TOOL_DEVICE_INFO,
    TOOL_DEVICE_TOOLS,
    TOOL_DISCONNECT_DEVICE,
    TOOL_DISCOVER_DEVICES,
    TOOL_FORGET_DEVICE,
    TOOL_LIST_DEVICES,
    TOOL_PAIR_DEVICE,
    TOOL_SEND_TO_DEVICE,
)
from agent_project.devices.gating import GatedCall, run_gated
from agent_project.devices.models import Device
from agent_project.devices.tool_args import (
    ConnectDeviceArgs,
    DeviceFilesArgs,
    DeviceInfoArgs,
    DeviceToolsArgs,
    DisconnectDeviceArgs,
    DiscoverDevicesArgs,
    ForgetDeviceArgs,
    ListDevicesArgs,
    PairDeviceArgs,
    SendToDeviceArgs,
)
from agent_project.policy import PolicyState
from agent_project.results import ToolObservation, observation

_ARGS = {
    TOOL_LIST_DEVICES: ListDevicesArgs,
    TOOL_DISCOVER_DEVICES: DiscoverDevicesArgs,
    TOOL_PAIR_DEVICE: PairDeviceArgs,
    TOOL_DEVICE_INFO: DeviceInfoArgs,
    TOOL_SEND_TO_DEVICE: SendToDeviceArgs,
    TOOL_CONNECT_DEVICE: ConnectDeviceArgs,
    TOOL_DEVICE_TOOLS: DeviceToolsArgs,
    TOOL_DEVICE_FILES: DeviceFilesArgs,
    TOOL_DISCONNECT_DEVICE: DisconnectDeviceArgs,
    TOOL_FORGET_DEVICE: ForgetDeviceArgs,
}
DEVICE_TOOL_NAMES = frozenset(_ARGS)
_DESCRIPTIONS = {
    TOOL_LIST_DEVICES: "List known devices (virtual ids, no addresses).",
    TOOL_DISCOVER_DEVICES: "Look for companion devices on the local network.",
    TOOL_PAIR_DEVICE: (
        "Pair with a device using the six digits it shows. The owner must "
        "give you the code; never guess it."
    ),
    TOOL_DEVICE_INFO: "Ask a paired device about itself.",
    TOOL_SEND_TO_DEVICE: (
        "Send one whitelisted command to a paired device, for example notify "
        "with title and text, or call_tool for a local tool. Python may ask "
        "the owner first."
    ),
    TOOL_CONNECT_DEVICE: "Connect to a paired device and refresh its tools.",
    TOOL_DEVICE_TOOLS: (
        "Ask a device which tools, local tools and paths it allows. Do this "
        "before using the device."
    ),
    TOOL_DEVICE_FILES: (
        "List or read one path on a paired device. The text stays in the "
        "answer; it is not saved into the store."
    ),
    TOOL_DISCONNECT_DEVICE: "Drop the live connection; the pairing stays.",
    TOOL_FORGET_DEVICE: "Remove a device and its pairing key.",
}


def device_specs() -> list[dict[str, Any]]:
    """Tool specs shown to the model only while the Devices feature is on."""
    return [
        openai.pydantic_function_tool(model, name=name, description=_DESCRIPTIONS[name])
        for name, model in _ARGS.items()
    ]


def _classify(name: str, args: Any) -> str:
    if name == TOOL_PAIR_DEVICE:
        return CLASS_PAIR
    if name == TOOL_FORGET_DEVICE:
        return CLASS_FORGET
    if name == TOOL_DISCONNECT_DEVICE:
        return CLASS_DISCONNECT
    if name == TOOL_SEND_TO_DEVICE:
        return COMMAND_CLASSES[args.command]
    return CLASS_READ


def _subject(name: str, args: Any, device: Device) -> str:
    if name != TOOL_SEND_TO_DEVICE:
        return f"{name.removesuffix('_device')} {device.name}"
    detail = _preview(args)
    return f"{args.command} on {device.name}" + (f": {detail}" if detail else "")


def _preview(args: SendToDeviceArgs) -> str:
    try:
        loaded = json.loads(args.args_json)
    except ValueError:
        return ""
    if not isinstance(loaded, dict):
        return ""
    text = str(loaded.get("text") or loaded.get("title") or loaded.get("name") or "")
    return text[:PREVIEW_CHARS]


def _send_arguments(args: SendToDeviceArgs) -> dict[str, Any] | None:
    try:
        loaded = json.loads(args.args_json or "{}")
    except ValueError:
        return None
    if not isinstance(loaded, dict):
        return None
    cleaned: dict[str, Any] = {}
    for key, value in loaded.items():
        if isinstance(value, dict):
            cleaned[str(key)] = {
                str(name): item for name, item in value.items() if isinstance(item, str)
            }
        elif isinstance(value, str):
            cleaned[str(key)] = value
        elif isinstance(value, int | float | bool):
            cleaned[str(key)] = str(value)
        else:
            return None
    return cleaned


def _run(name: str, args: Any, device: Device | None, checks: PolicyState):
    hub = checks.devices.hub
    if name == TOOL_LIST_DEVICES:
        return observation(
            STATUS_OK,
            "Known devices.",
            devices=[d.public() for d in hub.list_devices()],
        )
    if name == TOOL_DISCOVER_DEVICES:
        found = hub.discover(min(args.timeout_s, DISCOVER_MAX_S))
        return observation(
            STATUS_OK, "Discovery finished.", devices=[d.public() for d in found]
        )
    if name == TOOL_PAIR_DEVICE:
        paired = hub.pair(args.device_id, args.code)
        return observation(STATUS_OK, "Paired.", device=paired.public())
    if name == TOOL_DEVICE_INFO:
        reply = hub.send(args.device_id, "info", {})
        return observation(
            STATUS_OK, "Device info.", device=device.public(), reply=reply
        )
    if name == TOOL_CONNECT_DEVICE:
        connected = hub.connect(args.device_id)
        return observation(STATUS_OK, "Connected.", device=connected.public())
    if name == TOOL_DEVICE_TOOLS:
        tools = hub.send(args.device_id, CMD_LIST_TOOLS, {})
        paths = hub.send(args.device_id, CMD_LIST_PATHS, {})
        return observation(
            STATUS_OK,
            "Device tools.",
            device=device.public() if device else args.device_id,
            reply={"tools": tools, "paths": paths},
        )
    if name == TOOL_DEVICE_FILES:
        return _files(hub, args)
    if name == TOOL_SEND_TO_DEVICE:
        sent = _send_arguments(args)
        if sent is None:
            return observation(STATUS_INVALID, BAD_ARGS_JSON)
        reply = hub.send(args.device_id, args.command, sent)
        return observation(STATUS_OK, "Done.", device=args.device_id, reply=reply)
    if name == TOOL_DISCONNECT_DEVICE:
        hub.disconnect(args.device_id)
        return observation(STATUS_OK, "Disconnected.", device=args.device_id)
    hub.forget(args.device_id)
    return observation(STATUS_OK, "Forgotten.", device=args.device_id)


def _files(hub: Any, args: DeviceFilesArgs) -> ToolObservation:
    """Read or list on the device. The text is the observation, never a file."""
    if args.op == "list_dir":
        reply = hub.send(args.device_id, CMD_LIST_DIR, {"path": args.path})
        entries = reply.get("entries") if isinstance(reply.get("entries"), list) else []
        text = "\n".join(str(item) for item in entries)
    else:
        sent: dict[str, Any] = {"path": args.path, "offset": str(args.offset)}
        if args.limit is not None:
            sent["limit"] = str(args.limit)
        reply = hub.send(args.device_id, CMD_READ_FILE, sent)
        text = str(reply.get("text", ""))
    return observation(STATUS_OK, text, reply=reply)


def run_device_tool(
    name: str,
    arguments: str | dict[str, Any],
    gate: ConfirmationGate,
    checks: PolicyState,
) -> ToolObservation:
    """Run one device tool after the owner's permission level has decided."""
    if checks.devices is None:
        return observation(STATUS_INVALID, DEVICES_OFF_MESSAGE)
    model = _ARGS[name]
    args = (
        model.model_validate(arguments)
        if isinstance(arguments, dict)
        else model.model_validate_json(arguments or "{}")
    )
    try:
        device = _find(name, args, checks)
        return run_gated(
            GatedCall(
                tool=name,
                action=DEVICE_TOOL_ACTIONS.get(name),
                subject=_subject(name, args, device) if device else "",
                action_class=_classify(name, args),
                trusted=bool(device and device.trusted),
                level=checks.devices.level,
            ),
            gate,
            checks,
            lambda: _run(name, args, device, checks),
        )
    except BackendError as error:
        if str(error) == "denied":
            return observation(STATUS_DENIED, "denied")
        return observation(STATUS_NOT_FOUND, str(error))


def _find(name: str, args: Any, checks: PolicyState) -> Device | None:
    device_id = getattr(args, "device_id", None)
    if device_id is None:
        return None
    return checks.devices.hub.device(device_id)
