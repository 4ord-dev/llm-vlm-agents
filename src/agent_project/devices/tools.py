"""The device tools: specs for the model and the code that runs them."""

from __future__ import annotations

import json
import re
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
    CLASS_ACT,
    CLASS_DISCONNECT,
    CLASS_FORGET,
    CLASS_PAIR,
    CLASS_READ,
    CMD_DELETE,
    CMD_DESCRIBE_PORT,
    CMD_LIST_DIR,
    CMD_LIST_PATHS,
    CMD_LIST_PORTS,
    CMD_LIST_TOOLS,
    CMD_MKDIR,
    CMD_MOVE,
    CMD_PORT_CALL,
    CMD_PORT_MAN,
    CMD_READ_FILE,
    CMD_WRITE_FILE,
    COMMAND_CLASSES,
    DATE_HINT,
    DESCRIBE_FIRST,
    DEVICE_TOOL_ACTIONS,
    DEVICES_OFF_MESSAGE,
    DISCOVER_MAX_S,
    DOC_MAX,
    HINT_MAX,
    MAN_MAX,
    MAN_UNAVAILABLE,
    PORT_OP_CALL,
    PORT_OP_DESCRIBE,
    PORT_OP_LIST,
    PORT_OP_MAN,
    PORT_READ_PREFIX,
    PREVIEW_CHARS,
    STATUS_ALREADY_DONE,
    STATUS_BAD_ARGS,
    STATUS_MAN_UNAVAILABLE,
    TOOL_CONNECT_DEVICE,
    TOOL_DEVICE_FILES,
    TOOL_DEVICE_INFO,
    TOOL_DEVICE_PORTS,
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
from agent_project.devices.namespace import (
    KIND_COMPANION,
    KIND_ERROR,
    KIND_LIST,
    KIND_RESERVED,
    interpret_device_path,
    port_name,
    show_path,
)
from agent_project.devices.port_check import (
    bad_args,
    commands_of,
    done_key,
    lookup,
    spec_key,
)
from agent_project.devices.tool_args import (
    ConnectDeviceArgs,
    DeviceFilesArgs,
    DeviceInfoArgs,
    DevicePortsArgs,
    DeviceToolsArgs,
    DisconnectDeviceArgs,
    DiscoverDevicesArgs,
    ForgetDeviceArgs,
    ListDevicesArgs,
    PairDeviceArgs,
    SendToDeviceArgs,
)
from agent_project.files.save import emit_file_changed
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
    TOOL_DEVICE_PORTS: DevicePortsArgs,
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
        "List, read, or change one path on a paired device. Paths look like "
        "/device/<device_id>/home/.... Writes ask the owner. Text is not saved."
    ),
    TOOL_DEVICE_PORTS: (
        "Serial hardware on a paired device. list, then describe once, then "
        "call a command. If a command or argument is unclear, call man first. "
        "Port is COM3, /port/COM3, or /device/<id>/port/COM3. "
        "Text from the device is not saved."
    ),
    TOOL_DISCONNECT_DEVICE: "Drop the live connection; the pairing stays.",
    TOOL_FORGET_DEVICE: "Remove a device and its pairing key.",
}


def device_specs(hub: Any | None = None) -> list[dict[str, Any]]:
    """Tool specs shown to the model only while the Devices feature is on."""
    descriptions = dict(_DESCRIPTIONS)
    if hub is not None:
        hints = _usage_hints(hub)
        if hints:
            descriptions[TOOL_DEVICE_PORTS] = (
                f"{_DESCRIPTIONS[TOOL_DEVICE_PORTS]}\n{hints}"
            )
    return [
        openai.pydantic_function_tool(
            model, name=name, description=descriptions[name]
        )
        for name, model in _ARGS.items()
    ]


_LENGTH = re.compile(r"\{(\d+),(\d+)\}")


def _usage_hints(hub: Any) -> str:
    """One compact signature line per port the device already listed."""
    lines: list[str] = []
    for device in hub.list_devices():
        if not device.paired:
            continue
        for row in device.ports:
            if not isinstance(row, dict):
                continue
            port = str(row.get("port") or "")
            if not port:
                continue
            commands = hub.port_specs.get(spec_key(device.id, port))
            if not isinstance(commands, list):
                lines.append(f"{port} {DESCRIBE_FIRST}")
                continue
            lines.append(_signature_line(port, str(row.get("name") or ""), commands))
    return "\n".join(lines)


def _signature_line(port: str, device_name: str, commands: list[Any]) -> str:
    head = f"{port} {device_name}".strip() + ": "
    full = _join_signatures(commands, optionals=True, docs=True)
    if len(head) + len(full) <= HINT_MAX:
        return head + full
    shorter = _join_signatures(commands, optionals=False, docs=True)
    if len(head) + len(shorter) <= HINT_MAX:
        return head + shorter
    bare = _join_signatures(commands, optionals=False, docs=False)
    return (head + bare)[:HINT_MAX]


def _join_signatures(commands: list[Any], *, optionals: bool, docs: bool) -> str:
    parts: list[str] = []
    for item in commands:
        if isinstance(item, dict) and isinstance(item.get("name"), str):
            parts.append(_command_signature(item, optionals=optionals, docs=docs))
    return " | ".join(parts)


def _command_signature(item: dict[str, Any], *, optionals: bool, docs: bool) -> str:
    name = item["name"]
    raw = item.get("args")
    args = []
    if isinstance(raw, list):
        args = [arg for arg in raw if isinstance(arg, dict)]
    if _bare_enum(args):
        text = f"{name} {args[0]['values'][0]}"
    else:
        pieces = [
            _arg_piece(arg)
            for arg in args
            if optionals or arg.get("required")
        ]
        text = name if not pieces else f"{name} {' '.join(pieces)}"
    if not docs:
        return text
    doc = item.get("doc")
    if not isinstance(doc, str) or not doc.strip():
        return text
    return f"{text} — {' '.join(doc.split())[:DOC_MAX]}"


def _bare_enum(args: list[dict[str, Any]]) -> bool:
    if len(args) != 1 or args[0].get("type") != "enum":
        return False
    values = args[0].get("values")
    return isinstance(values, list) and len(values) == 1


def _arg_piece(arg: dict[str, Any]) -> str:
    required = bool(arg.get("required"))
    body = f"{arg.get('name', '')}:{_type_hint(arg, with_range=required)}"
    return f"<{body}>" if required else f"[{body}]"


def _type_hint(arg: dict[str, Any], *, with_range: bool) -> str:
    kind = str(arg.get("type", "string"))
    if kind == "int":
        low, high = arg.get("min"), arg.get("max")
        if (
            with_range
            and isinstance(low, int)
            and isinstance(high, int)
            and not isinstance(low, bool)
            and not isinstance(high, bool)
        ):
            return f"int {low}-{high}"
        return "int"
    if kind == "enum" and isinstance(arg.get("values"), list):
        return "|".join(str(item) for item in arg["values"])
    pattern = arg.get("pattern")
    if isinstance(pattern, str) and "T" in pattern and "{2}" in pattern:
        return DATE_HINT
    if isinstance(pattern, str):
        found = _LENGTH.search(pattern)
        if found is not None:
            return f"str {found.group(1)}-{found.group(2)}"
    return "str"


_WRITE_OPS = frozenset({"write_file", "mkdir", "move", "delete"})


def _classify(name: str, args: Any) -> str:
    if name == TOOL_PAIR_DEVICE:
        return CLASS_PAIR
    if name == TOOL_FORGET_DEVICE:
        return CLASS_FORGET
    if name == TOOL_DISCONNECT_DEVICE:
        return CLASS_DISCONNECT
    if name == TOOL_SEND_TO_DEVICE:
        return COMMAND_CLASSES[args.command]
    if name == TOOL_DEVICE_FILES and args.op in _WRITE_OPS:
        return CLASS_ACT
    if name == TOOL_DEVICE_PORTS and _port_needs_confirm(args):
        return CLASS_ACT
    return CLASS_READ


def _subject(name: str, args: Any, device: Device) -> str:
    if name == TOOL_DEVICE_FILES:
        return f"{args.op} {args.path}"
    if name == TOOL_DEVICE_PORTS:
        return _port_subject(args, device)
    if name != TOOL_SEND_TO_DEVICE:
        return f"{name.removesuffix('_device')} {device.name}"
    detail = _preview(args)
    return f"{args.command} on {device.name}" + (f": {detail}" if detail else "")


def _port_needs_confirm(args: DevicePortsArgs) -> bool:
    """List, describe and man are reads. A get_ call is a read too."""
    if args.op in (PORT_OP_LIST, PORT_OP_DESCRIBE, PORT_OP_MAN):
        return False
    if args.op != PORT_OP_CALL:
        return True
    return not str(args.command or "").startswith(PORT_READ_PREFIX)


def _port_subject(args: DevicePortsArgs, device: Device) -> str:
    """Device, port, command and args, so the confirm dialog can name them."""
    command = args.command or args.op
    parts = [device.name, args.port or "", command]
    if args.op == PORT_OP_CALL and args.args_json not in ("", "{}"):
        parts.append(args.args_json[:PREVIEW_CHARS])
    return " · ".join(part for part in parts if part)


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
        shown = device.id if device is not None else args.device_id
        ports: dict[str, Any] = {}
        allowed = device.allowed_tools if device is not None else []
        if CMD_LIST_PORTS in allowed:
            ports = hub.send(args.device_id, CMD_LIST_PORTS, {})
        message = "Device tools."
        listed = _list_text(ports)
        if listed:
            message = f"{message}\n{listed}"
        return observation(
            STATUS_OK,
            message,
            device=device.public() if device else args.device_id,
            reply={
                "tools": tools,
                "paths": _prefix_paths(shown, paths),
                "ports": ports,
            },
        )
    if name == TOOL_DEVICE_PORTS:
        return _ports(hub, args, device, checks)
    if name == TOOL_DEVICE_FILES:
        return _files(hub, args, device)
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


def _format_arg(spec: dict[str, Any]) -> str:
    name = str(spec.get("name", ""))
    kind = str(spec.get("type", "string"))
    if kind == "int":
        low, high = spec.get("min"), spec.get("max")
        span = ""
        if isinstance(low, int) and isinstance(high, int):
            if not isinstance(low, bool) and not isinstance(high, bool):
                span = f" {low}-{high}"
        default = f" = {spec['default']}" if "default" in spec else ""
        base = f"{name}: int{span}{default}"
    elif kind == "enum" and isinstance(spec.get("values"), list):
        shown = "|".join(str(item) for item in spec["values"])
        base = f"{name}: {shown}"
    else:
        pattern = spec.get("pattern")
        if isinstance(pattern, str) and pattern:
            base = f"{name}: {pattern}"
        else:
            base = f"{name}: string"
    return _with_doc(base, spec)


def _with_doc(text: str, spec: dict[str, Any]) -> str:
    doc = spec.get("doc")
    if not isinstance(doc, str) or not doc.strip():
        return text
    short = " ".join(doc.split())[:DOC_MAX]
    return f"{text} — {short}"


def _format_command(item: dict[str, Any]) -> str:
    raw = item.get("args")
    args = raw if isinstance(raw, list) else []
    inside = ", ".join(_format_arg(arg) for arg in args if isinstance(arg, dict))
    return f"{item.get('name', '')}({inside}): {item.get('description', '')}"


def _command_lines(commands: Any, detailed: bool) -> list[str]:
    if not isinstance(commands, list):
        return []
    lines: list[str] = []
    for item in commands:
        if isinstance(item, str):
            lines.append(item)
            continue
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            continue
        if detailed:
            lines.append(_format_command(item))
            continue
        lines.append(item["name"])
    return lines


def _list_text(reply: Any) -> str:
    rows = reply.get("ports") if isinstance(reply, dict) else None
    if not isinstance(rows, list) or not rows:
        return ""
    lines: list[str] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = f"{row.get('port', '')} {row.get('name', '')}".strip()
        if title:
            lines.append(title)
        lines.extend(_command_lines(row.get("commands"), detailed=False))
    return "\n".join(lines)


def _port_arguments(raw: str) -> dict[str, Any] | None:
    try:
        loaded = json.loads(raw or "{}")
    except ValueError:
        return None
    if not isinstance(loaded, dict):
        return None
    return loaded


def _remember_spec(hub: Any, device_id: str, port: str, reply: Any) -> list[Any] | None:
    commands = commands_of(reply)
    if commands is None:
        return None
    hub.port_specs[spec_key(device_id, port)] = commands
    return commands


def _spec_for(hub: Any, device_id: str, port: str) -> list[Any] | None:
    key = spec_key(device_id, port)
    cached = hub.port_specs.get(key)
    if isinstance(cached, list):
        return cached
    reply = hub.send(device_id, CMD_DESCRIBE_PORT, {"port": port})
    return _remember_spec(hub, device_id, port, reply)


def _reject_port_call(
    hub: Any, args: DevicePortsArgs, device: Device, checks: PolicyState
):
    """Bad or repeated calls never ask the owner and never send port_call."""
    try:
        port = port_name(args.port or "", device.id, device.name)
    except ValueError as error:
        return observation(STATUS_INVALID, str(error))
    if not args.command:
        return observation(STATUS_INVALID, "Name a command.")
    parsed = _port_arguments(args.args_json)
    if parsed is None:
        return observation(STATUS_INVALID, BAD_ARGS_JSON)
    commands = _spec_for(hub, device.id, port)
    if commands is None:
        return observation(STATUS_NOT_FOUND, "That port has no described commands.")
    known, spec = lookup(commands, args.command)
    if not known:
        return observation(STATUS_NOT_FOUND, f"Unknown command {args.command}.")
    if spec is not None:
        line = bad_args(args.command, spec, parsed)
        if line is not None:
            return observation(STATUS_BAD_ARGS, line)
    if not _port_needs_confirm(args):
        return None
    key = done_key(device.id, port, args.command, parsed)
    earlier = checks.port_done.get(key)
    if earlier is None:
        return None
    return observation(STATUS_ALREADY_DONE, earlier)


def _man_unavailable(
    device: Device | None, name: str, *, force: bool = False
) -> ToolObservation | None:
    """port_man missing from allow is never reported as not_found."""
    if not force and (device is None or CMD_PORT_MAN in device.capabilities):
        return None
    return observation(STATUS_MAN_UNAVAILABLE, MAN_UNAVAILABLE.format(name=name))


def _ports(
    hub: Any, args: DevicePortsArgs, device: Device | None, checks: PolicyState
) -> ToolObservation:
    """List, describe or call. Device text stays in the observation."""
    device_id = device.id if device is not None else args.device_id
    device_name = device.name if device is not None else ""
    if args.op == PORT_OP_LIST:
        reply = hub.send(device_id, CMD_LIST_PORTS, {})
        text = _list_text(reply) or "No serial ports."
        return observation(STATUS_OK, text, reply=reply)
    try:
        port = port_name(args.port or "", device_id, device_name)
    except ValueError as error:
        return observation(STATUS_INVALID, str(error))
    if args.op == PORT_OP_DESCRIBE:
        reply = hub.send(device_id, CMD_DESCRIBE_PORT, {"port": port})
        _remember_spec(hub, device_id, port, reply)
        lines = _command_lines(reply.get("commands"), detailed=True)
        text = "\n".join(lines) if lines else "No commands."
        return observation(STATUS_OK, text, reply=reply)
    if args.op == PORT_OP_MAN:
        if not args.command:
            return observation(STATUS_INVALID, "Name a command.")
        refused = _man_unavailable(device, device_name or device_id)
        if refused is not None:
            return refused
        try:
            reply = hub.send(
                device_id, CMD_PORT_MAN, {"port": port, "command": args.command}
            )
        except BackendError as error:
            if CMD_PORT_MAN in str(error):
                return _man_unavailable(device, device_name or device_id, force=True)
            raise
        manual = str(reply.get("man") or "")
        manual = " ".join(manual.split())[:MAN_MAX]
        return observation(
            STATUS_OK, manual, reply={"name": args.command, "man": manual}
        )
    if not args.command:
        return observation(STATUS_INVALID, "Name a command.")
    parsed = _port_arguments(args.args_json)
    if parsed is None:
        return observation(STATUS_INVALID, BAD_ARGS_JSON)
    reply = hub.send(
        device_id,
        CMD_PORT_CALL,
        {"port": port, "command": args.command, "args": parsed},
    )
    result = observation(STATUS_OK, json.dumps(reply), reply=reply)
    if device is not None and _port_needs_confirm(args):
        checks.port_done[done_key(device.id, port, args.command, parsed)] = result.text
    return result


def _prefix_paths(device_id: str, payload: Any) -> Any:
    """Companion paths become /device/<id>/... and every path carries read_only."""
    if not isinstance(payload, dict):
        return payload
    items = payload.get("paths")
    if not isinstance(items, list):
        return payload
    rewritten: list[Any] = []
    for item in items:
        if not isinstance(item, dict) or "path" not in item:
            rewritten.append(item)
            continue
        copy = dict(item)
        copy["path"] = show_path(device_id, str(item["path"]))
        copy["read_only"] = bool(item.get("read_only", False))
        rewritten.append(copy)
    return {**payload, "paths": rewritten}


def _files(hub: Any, args: DeviceFilesArgs, device: Device | None) -> ToolObservation:
    """Read or change on the device. File text is the observation, never a file."""
    device_id = device.id if device is not None else args.device_id
    device_name = device.name if device is not None else ""
    view = interpret_device_path(args.path, device_id, device_name)
    if view.kind == KIND_LIST:
        paired = [item.public() for item in hub.list_devices() if item.paired]
        return observation(STATUS_OK, "Paired devices.", devices=paired)
    if view.kind == KIND_RESERVED:
        return observation(STATUS_OK, view.message)
    if view.kind == KIND_ERROR:
        return observation(STATUS_INVALID, view.message)
    destination = ""
    if args.to:
        target = interpret_device_path(args.to, device_id, device_name)
        if target.kind != KIND_COMPANION:
            message = target.message or "The destination must name this device."
            return observation(STATUS_INVALID, message)
        destination = target.companion
    return _send_file(hub, args, view.companion, destination)


def _send_file(
    hub: Any, args: DeviceFilesArgs, path: str, destination: str
) -> ToolObservation:
    if args.op == "list_dir":
        reply = hub.send(args.device_id, CMD_LIST_DIR, {"path": path})
        entries = reply.get("entries") if isinstance(reply.get("entries"), list) else []
        text = "\n".join(str(item) for item in entries)
        return observation(STATUS_OK, text, reply=reply)
    if args.op == "read_file":
        sent: dict[str, Any] = {"path": path, "offset": str(args.offset)}
        if args.limit is not None:
            sent["limit"] = str(args.limit)
        reply = hub.send(args.device_id, CMD_READ_FILE, sent)
        return observation(STATUS_OK, str(reply.get("text", "")), reply=reply)
    if args.op == "write_file":
        reply = hub.send(
            args.device_id,
            CMD_WRITE_FILE,
            {"path": path, "text": args.text or "", "overwrite": args.overwrite},
        )
        emit_file_changed(args.path)
        count = reply.get("bytes", 0)
        return observation(STATUS_OK, f"Wrote {count} bytes to {args.path}.")
    if args.op == "mkdir":
        hub.send(args.device_id, CMD_MKDIR, {"path": path})
        return observation(STATUS_OK, f"Created {args.path}.")
    if args.op == "move":
        hub.send(args.device_id, CMD_MOVE, {"path": path, "to": destination})
        return observation(STATUS_OK, f"Moved {args.path} to {args.to}.")
    hub.send(args.device_id, CMD_DELETE, {"path": path})
    return observation(STATUS_OK, f"Deleted {args.path}.")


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
        if (
            name == TOOL_DEVICE_PORTS
            and args.op == PORT_OP_CALL
            and device is not None
        ):
            early = _reject_port_call(checks.devices.hub, args, device, checks)
            if early is not None:
                return early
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
