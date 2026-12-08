"""Keep a model from looping on a broken widget: repeats, fallbacks, stale history."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from agent_project.consts import (
    STATUS_INVALID,
    TOOL_SHOW_INTERACTIVE,
    TOOL_SHOW_WIDGET,
    WIDGET_STUB_ARGUMENTS,
)
from agent_project.widget_help import catalog_match
from agent_project.widget_normalise import loads_loose, normalise_spec

WIDGET_TOOLS = frozenset({TOOL_SHOW_WIDGET, TOOL_SHOW_INTERACTIVE})


def _arguments_dict(arguments: Any) -> dict[str, Any]:
    if isinstance(arguments, dict):
        return arguments
    try:
        data = json.loads(arguments or "{}")
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _spec_dict(raw: Any) -> dict[str, Any] | None:
    if isinstance(raw, str):
        try:
            raw = loads_loose(raw)
        except ValueError:
            return None
    return raw if isinstance(raw, dict) else None


def spec_fingerprint(arguments: Any) -> str | None:
    """A hash of the normalised spec in a show_widget call, or None without one."""
    spec = _spec_dict(_arguments_dict(arguments).get("spec"))
    if spec is None:
        return None
    canonical = json.dumps(normalise_spec(spec), sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


def fallback_example(arguments: Any) -> tuple[str, str] | None:
    """(example name, title) for a failed catalog-like request, or None."""
    data = _arguments_dict(arguments)
    title = str(data.get("title") or "Widget")
    name = catalog_match(_spec_dict(data.get("spec")), title)
    if name is None:
        return None
    return name, title


def stub_failed_widget_calls(messages: list[dict[str, Any]]) -> None:
    """Collapse the arguments of earlier failed widget calls into a one-line stub."""
    failed = {
        message.get("tool_call_id")
        for message in messages
        if message.get("role") == "tool" and _is_invalid(message.get("content"))
    }
    for message in messages:
        for call in message.get("tool_calls") or []:
            function = call.get("function") or {}
            if call.get("id") in failed and function.get("name") in WIDGET_TOOLS:
                function["arguments"] = json.dumps({"note": WIDGET_STUB_ARGUMENTS})


def _is_invalid(content: Any) -> bool:
    try:
        return json.loads(content).get("status") == STATUS_INVALID
    except (TypeError, ValueError, AttributeError):
        return False
