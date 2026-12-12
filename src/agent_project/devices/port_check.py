"""Check a device_ports call against the described command before it is sent."""

from __future__ import annotations

import json
import re
from typing import Any

from agent_project.devices.constants import DOC_MAX, STATUS_BAD_ARGS

_SPEC_SEP = "\n"


def spec_key(device_id: str, port: str) -> str:
    return f"{device_id}{_SPEC_SEP}{port}"


def done_key(device_id: str, port: str, command: str, args: dict[str, Any]) -> str:
    blob = json.dumps(args, sort_keys=True, separators=(",", ":"))
    return f"{device_id}{_SPEC_SEP}{port}{_SPEC_SEP}{command}{_SPEC_SEP}{blob}"


def commands_of(reply: Any) -> list[Any] | None:
    """Arg specs from a describe reply, or None when the port is not described."""
    if not isinstance(reply, dict) or reply.get("ok") is False:
        return None
    commands = reply.get("commands")
    if isinstance(commands, list):
        return commands
    return None


def lookup(commands: list[Any], name: str) -> tuple[bool, dict[str, Any] | None]:
    """Whether `name` is on the port, and its arg spec when the device sent one."""
    known = False
    spec: dict[str, Any] | None = None
    for item in commands:
        if isinstance(item, str) and item == name:
            known = True
            continue
        if isinstance(item, dict) and item.get("name") == name:
            known = True
            spec = item
    return known, spec


def bad_args(command: str, spec: dict[str, Any], args: dict[str, Any]) -> str | None:
    """One line the model can fix, or None when the call matches the spec."""
    raw = spec.get("args")
    declared = []
    if isinstance(raw, list):
        declared = [item for item in raw if isinstance(item, dict)]
    names = {str(item.get("name", "")) for item in declared}
    unknown = [str(key) for key in args if str(key) not in names]
    missing = [
        str(item.get("name", ""))
        for item in declared
        if item.get("required") and str(item.get("name", "")) not in args
    ]
    problems = [_value_problem(item, args) for item in declared]
    problems = [item for item in problems if item]
    if not unknown and not missing and not problems:
        return None
    takes = ", ".join(_phrase(item) for item in declared) or "no arguments"
    line = f"{STATUS_BAD_ARGS}: {command} takes {takes}"
    if missing:
        line = f"{line}; missing {', '.join(missing)}"
    if unknown:
        line = f"{line}; got {', '.join(unknown)}"
    if problems:
        line = f"{line}; {'; '.join(problems)}"
    return line


def _phrase(spec: dict[str, Any]) -> str:
    name = str(spec.get("name", ""))
    kind = str(spec.get("type", "string"))
    detail = _detail(spec, kind)
    if spec.get("required"):
        detail = f"{detail}, required"
    elif "default" in spec:
        detail = f"{detail}, default {spec['default']}"
    phrase = f"{name} ({detail})"
    doc = spec.get("doc")
    if isinstance(doc, str) and doc.strip():
        phrase = f"{phrase}: {' '.join(doc.split())[:DOC_MAX]}"
    return phrase


def _detail(spec: dict[str, Any], kind: str) -> str:
    if kind == "int":
        low, high = spec.get("min"), spec.get("max")
        if _real_int(low) and _real_int(high):
            return f"int {low}-{high}"
        return "int"
    if kind == "enum" and isinstance(spec.get("values"), list):
        return "|".join(str(item) for item in spec["values"])
    pattern = spec.get("pattern")
    if isinstance(pattern, str) and pattern:
        return f"string matching {pattern}"
    return "string"


def _value_problem(spec: dict[str, Any], args: dict[str, Any]) -> str:
    name = str(spec.get("name", ""))
    if name not in args:
        return ""
    value = args[name]
    kind = str(spec.get("type", "string"))
    if kind == "int":
        return _int_problem(name, value, spec)
    if kind == "enum":
        values = spec.get("values")
        if isinstance(values, list) and value not in values:
            return f"{name} must be one of {'|'.join(str(item) for item in values)}"
        return ""
    if not isinstance(value, str):
        return f"{name} must be a string"
    pattern = spec.get("pattern")
    if not isinstance(pattern, str) or not pattern:
        return ""
    try:
        matched = re.fullmatch(pattern, value) is not None
    except re.error:
        return ""
    if matched:
        return ""
    return f"{name} does not match {pattern}"


def _int_problem(name: str, value: Any, spec: dict[str, Any]) -> str:
    if not _real_int(value):
        return f"{name} is not an int"
    low, high = spec.get("min"), spec.get("max")
    if _real_int(low) and _real_int(high) and not low <= value <= high:
        return f"{name} {value} is outside {low}-{high}"
    return ""


def _real_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)
