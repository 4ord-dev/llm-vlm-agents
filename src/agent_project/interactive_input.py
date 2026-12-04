"""Detect keyboard, mouse, and trackpad so interactives can match the owner."""

from __future__ import annotations

import sys

from agent_project.consts import (
    INPUT_METHOD_KEYBOARD,
    INPUT_METHOD_MOUSE,
    INPUT_METHOD_TRACKPAD,
    INTERACTIVE_ENGINE_NAME,
    MAX_INTERACTIVE_CODE_CHARS,
    MAX_INTERACTIVE_PER_TURN,
)

_DARWIN = "darwin"


def detect_input_methods() -> dict[str, object]:
    """Return methods present on this machine and the preferred pointer."""
    methods = [INPUT_METHOD_KEYBOARD]
    preferred = INPUT_METHOD_MOUSE
    qt_methods = _qt_pointers()
    if qt_methods:
        methods.extend(item for item in qt_methods if item not in methods)
        if INPUT_METHOD_TRACKPAD in qt_methods:
            preferred = INPUT_METHOD_TRACKPAD
        elif INPUT_METHOD_MOUSE in qt_methods:
            preferred = INPUT_METHOD_MOUSE
    elif sys.platform == _DARWIN:
        methods.extend([INPUT_METHOD_MOUSE, INPUT_METHOD_TRACKPAD])
        preferred = INPUT_METHOD_TRACKPAD
    else:
        methods.append(INPUT_METHOD_MOUSE)
    return {
        "methods": methods,
        "preferred_pointer": preferred,
        "engine": INTERACTIVE_ENGINE_NAME,
    }


def engine_info() -> dict[str, object]:
    """What MCP hosts need to render or call the same interactive engine."""
    profile = detect_input_methods()
    return {
        "engine": INTERACTIVE_ENGINE_NAME,
        "backends": ["tui", "gui", "mcp"],
        "allowed_imports": ["textual", "random", "math"],
        "max_code_chars": MAX_INTERACTIVE_CODE_CHARS,
        "max_per_turn": MAX_INTERACTIVE_PER_TURN,
        "input": profile,
    }


def _qt_pointers() -> list[str]:
    try:
        from PySide6.QtGui import QInputDevice
    except Exception:
        return []
    found: list[str] = []
    try:
        devices = QInputDevice.devices()
    except Exception:
        return []
    for device in devices:
        kind = _device_kind(device)
        if kind and kind not in found:
            found.append(kind)
    return found


def _device_kind(device: object) -> str | None:
    type_name = type(device).__name__.casefold()
    raw_name = getattr(device, "name", "")
    text = str(raw_name() if callable(raw_name) else raw_name)
    blob = f"{type_name} {text}".casefold()
    if "keyboard" in blob:
        return INPUT_METHOD_KEYBOARD
    if "trackpad" in blob or "touchpad" in blob or "touch" in blob:
        return INPUT_METHOD_TRACKPAD
    if "mouse" in blob or "pointer" in blob:
        return INPUT_METHOD_MOUSE
    return None
