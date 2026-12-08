"""The Bluetooth tools: specs for the model and the code that runs them."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

import openai

from agent_project.bluetooth.backends.base import BluetoothError
from agent_project.bluetooth.constants import (
    BAD_VALUE,
    BLUETOOTH_OFF_MESSAGE,
    BT_TOOL_ACTIONS,
    CHARACTERISTIC_NAMES,
    CLASSIC_NOTE,
    MAX_WRITE_BYTES,
    PAIR_NOTE,
    TOOL_BT_CONNECT,
    TOOL_BT_DISCONNECT,
    TOOL_BT_FORGET,
    TOOL_BT_LIST_KNOWN,
    TOOL_BT_READ,
    TOOL_BT_SCAN,
    TOOL_BT_WRITE,
    UUID_HEART_MEASUREMENT,
)
from agent_project.bluetooth.ids import normalize_uuid
from agent_project.bluetooth.tool_args import (
    BtConnectArgs,
    BtDisconnectArgs,
    BtForgetArgs,
    BtListKnownArgs,
    BtReadArgs,
    BtScanArgs,
    BtWriteArgs,
)
from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    STATUS_INVALID,
    STATUS_NOT_FOUND,
    STATUS_OK,
)
from agent_project.devices.constants import (
    CLASS_ACT,
    CLASS_DISCONNECT,
    CLASS_FORGET,
    CLASS_READ,
)
from agent_project.devices.gating import GatedCall, run_gated
from agent_project.policy import PolicyState
from agent_project.results import ToolObservation, observation

_ARGS = {
    TOOL_BT_SCAN: BtScanArgs,
    TOOL_BT_LIST_KNOWN: BtListKnownArgs,
    TOOL_BT_CONNECT: BtConnectArgs,
    TOOL_BT_READ: BtReadArgs,
    TOOL_BT_WRITE: BtWriteArgs,
    TOOL_BT_DISCONNECT: BtDisconnectArgs,
    TOOL_BT_FORGET: BtForgetArgs,
}
BT_TOOL_NAMES = frozenset(_ARGS)
_CLASSES = {
    TOOL_BT_CONNECT: CLASS_DISCONNECT,
    TOOL_BT_DISCONNECT: CLASS_DISCONNECT,
    TOOL_BT_WRITE: CLASS_ACT,
    TOOL_BT_FORGET: CLASS_FORGET,
}
_DESCRIPTIONS = {
    TOOL_BT_SCAN: "Listen for nearby Bluetooth LE devices (virtual ids, RSSI).",
    TOOL_BT_LIST_KNOWN: (
        "List Bluetooth devices in groups connected / known / nearby (LE and "
        "classic merged). `system_connected` is the operating system's state "
        "(headphones playing audio count); `app_link` only means this app holds "
        "a GATT connection. Treat a device as connected if either is true."
    ),
    TOOL_BT_CONNECT: "Connect to a device from the last scan. Python may ask first.",
    TOOL_BT_READ: "Read one characteristic of a connected device.",
    TOOL_BT_WRITE: "Write hex bytes to one characteristic. Python asks the owner.",
    TOOL_BT_DISCONNECT: "Disconnect a device.",
    TOOL_BT_FORGET: "Forget a device in the local registry.",
}
PRINTABLE_FIRST = 0x20
PRINTABLE_LAST = 0x7E
HEART_RATE_BYTES = 2


def bt_specs() -> list[dict[str, Any]]:
    """Tool specs shown to the model only while the Bluetooth feature is on."""
    return [
        openai.pydantic_function_tool(model, name=name, description=_DESCRIPTIONS[name])
        for name, model in _ARGS.items()
    ]


def _printable(data: bytes) -> str:
    if data and all(PRINTABLE_FIRST <= byte <= PRINTABLE_LAST for byte in data):
        return data.decode("ascii")
    return ""


def _decoded(uuid: str, data: bytes) -> dict[str, Any]:
    fields: dict[str, Any] = {"hex": data.hex()}
    if text := _printable(data):
        fields["text"] = text
    if uuid == UUID_HEART_MEASUREMENT and len(data) >= HEART_RATE_BYTES:
        fields["heart_rate_bpm"] = data[1]
    return fields


def _hex_value(text: str) -> bytes | None:
    try:
        data = bytes.fromhex(text)
    except ValueError:
        return None
    return data if 0 < len(data) <= MAX_WRITE_BYTES else None


def _subject(name: str, args: Any, checks: PolicyState) -> str:
    service = checks.bluetooth.service
    target = service.device(args.id).name
    if name == TOOL_BT_WRITE:
        uuid = normalize_uuid(args.characteristic)
        label = CHARACTERISTIC_NAMES.get(uuid, uuid)
        return f"write {args.value} to {label} on {target}"
    return f"{name.removeprefix('bt_')} {target}"


def _run(name: str, args: Any, checks: PolicyState) -> ToolObservation:
    service = checks.bluetooth.service
    if name == TOOL_BT_SCAN:
        found, hint = service.scan(args.timeout_s)
        return observation(
            STATUS_OK,
            "Scan finished.",
            devices=[device.public() for device in found],
            hint=hint,
        )
    if name == TOOL_BT_LIST_KNOWN:
        view = service.view()
        return observation(
            STATUS_OK,
            "Bluetooth devices.",
            connected=[device.public() for device in view.connected],
            known=[device.public() for device in view.known],
            nearby=[device.public() for device in view.nearby],
            unnamed_nearby=len(view.unnamed),
            note=CLASSIC_NOTE,
        )
    if name == TOOL_BT_CONNECT:
        tree = service.connect(args.id)
        return observation(
            STATUS_OK,
            "Connected.",
            services=[asdict(item) for item in tree],
            note=PAIR_NOTE,
        )
    if name == TOOL_BT_READ:
        uuid = normalize_uuid(args.characteristic)
        return observation(
            STATUS_OK, "Read.", **_decoded(uuid, service.read(args.id, uuid))
        )
    if name == TOOL_BT_WRITE:
        service.write(
            args.id, normalize_uuid(args.characteristic), _hex_value(args.value)
        )
        return observation(STATUS_OK, "Written.")
    if name == TOOL_BT_DISCONNECT:
        service.disconnect(args.id)
        return observation(STATUS_OK, "Disconnected.")
    service.forget(args.id)
    return observation(STATUS_OK, "Forgotten.")


def run_bt_tool(
    name: str,
    arguments: str | dict[str, Any],
    gate: ConfirmationGate,
    checks: PolicyState,
) -> ToolObservation:
    """Run one Bluetooth tool after the owner's permission level has decided."""
    if checks.bluetooth is None:
        return observation(STATUS_INVALID, BLUETOOTH_OFF_MESSAGE)
    model = _ARGS[name]
    args = (
        model.model_validate(arguments)
        if isinstance(arguments, dict)
        else model.model_validate_json(arguments or "{}")
    )
    try:
        if name == TOOL_BT_WRITE and _hex_value(args.value) is None:
            return observation(STATUS_INVALID, BAD_VALUE.format(limit=MAX_WRITE_BYTES))
        if name in BT_TOOL_ACTIONS:
            subject = _subject(name, args, checks)
        else:
            subject = ""
        if name in (TOOL_BT_READ, TOOL_BT_WRITE):
            normalize_uuid(args.characteristic)
        return run_gated(
            GatedCall(
                tool=name,
                action=BT_TOOL_ACTIONS.get(name),
                subject=subject,
                action_class=_CLASSES.get(name, CLASS_READ),
                trusted=False,
                level=checks.bluetooth.level,
            ),
            gate,
            checks,
            lambda: _run(name, args, checks),
        )
    except (BluetoothError, ValueError) as error:
        return observation(STATUS_NOT_FOUND, str(error))
