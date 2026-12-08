"""The device tools: specs for the model and the code that runs them."""

from __future__ import annotations

import json
from typing import Any

import openai

from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    STATUS_CONFIRMATION_REQUIRED,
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
    COMMAND_CLASSES,
    DENIED_BY_LEVEL,
    DEVICE_TOOL_ACTIONS,
    DEVICES_OFF_MESSAGE,
    DISCOVER_MAX_S,
    PREVIEW_CHARS,
    TOOL_DEVICE_INFO,
    TOOL_DISCONNECT_DEVICE,
    TOOL_DISCOVER_DEVICES,
    TOOL_FORGET_DEVICE,
    TOOL_LIST_DEVICES,
    TOOL_PAIR_DEVICE,
    TOOL_SEND_TO_DEVICE,
    VERDICT_ALLOW,
    VERDICT_ASK,
    VERDICT_DENY,
)
from agent_project.devices.models import Device
from agent_project.devices.policy import decide
from agent_project.devices.tool_args import (
    DeviceInfoArgs,
    DisconnectDeviceArgs,
    DiscoverDevicesArgs,
    ForgetDeviceArgs,
    ListDevicesArgs,
    PairDeviceArgs,
    SendToDeviceArgs,
)
from agent_project.policy import PolicyState, injection_text
from agent_project.results import ToolObservation, observation

_ARGS = {
    TOOL_LIST_DEVICES: ListDevicesArgs,
    TOOL_DISCOVER_DEVICES: DiscoverDevicesArgs,
    TOOL_PAIR_DEVICE: PairDeviceArgs,
    TOOL_DEVICE_INFO: DeviceInfoArgs,
    TOOL_SEND_TO_DEVICE: SendToDeviceArgs,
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
        "with title and text. Python may ask the owner first."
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


def _send_arguments(args: SendToDeviceArgs) -> dict[str, str] | None:
    try:
        loaded = json.loads(args.args_json or "{}")
    except ValueError:
        return None
    if not isinstance(loaded, dict):
        return None
    return {str(key): str(value) for key, value in loaded.items()}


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


def _verdict(level: str, device: Device | None, klass: str, checks: PolicyState):
    verdict = decide(level, bool(device and device.trusted), klass)
    tainted = checks.taint_guard and checks.tainted_by is not None
    if verdict == VERDICT_ALLOW and klass != CLASS_READ and tainted:
        return VERDICT_ASK
    return verdict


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
        klass = _classify(name, args)
        level = checks.devices.level
        verdict = _verdict(level, device, klass, checks)
        if verdict == VERDICT_DENY:
            return observation(
                STATUS_DENIED, DENIED_BY_LEVEL.format(level=level, tool=name)
            )
        action = DEVICE_TOOL_ACTIONS.get(name)
        subject = _subject(name, args, device) if device else ""
        if verdict == VERDICT_ASK and not gate.is_granted(action, subject):
            return observation(
                STATUS_CONFIRMATION_REQUIRED,
                f"Python blocked {name} until the owner confirms.",
                confirm_subject=subject,
            )
        result = _run(name, args, device, checks)
        if verdict == VERDICT_ASK:
            gate.deny(action, subject)
        _scan(result, checks)
        if verdict == VERDICT_ALLOW and klass != CLASS_READ:
            return _with_auto(result, level, subject)
        return result
    except BackendError as error:
        return observation(STATUS_NOT_FOUND, str(error))


def _find(name: str, args: Any, checks: PolicyState) -> Device | None:
    device_id = getattr(args, "device_id", None)
    if device_id is None:
        return None
    return checks.devices.hub.device(device_id)


def _scan(result: ToolObservation, checks: PolicyState) -> None:
    """Text that came from a device may carry an injected instruction."""
    marker = injection_text(result.text)
    if marker is not None:
        checks.taint(marker)


def _with_auto(result: ToolObservation, level: str, subject: str) -> ToolObservation:
    return ToolObservation(
        text=result.text,
        status=result.status,
        confirm_subject=subject,
        auto_policy=level,
    )
