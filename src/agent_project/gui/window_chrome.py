"""Window flags and safe-area handling for the full-size-content look on macOS."""

from __future__ import annotations

import importlib
import sys
import warnings

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

_EXPANDED_HINTS = ("ExpandedClientAreaHint", "NoTitleBarBackgroundHint")


def apply_window_flags(window: QWidget) -> bool:
    """Extend content under the title bar (Qt 6.9+, macOS). False if unsupported."""
    if sys.platform != "darwin":
        return False
    hints = [getattr(Qt.WindowType, name, None) for name in _EXPANDED_HINTS]
    if any(hint is None for hint in hints):
        return False
    with warnings.catch_warnings():
        # PySide reports the enum alias of ExpandedClientAreaHint as deprecated.
        warnings.simplefilter("ignore", DeprecationWarning)
        for hint in hints:
            window.setWindowFlag(hint, True)
    return True


def safe_top_margin(window: QWidget) -> int:
    """Height under the title bar that content must leave free (traffic lights)."""
    handle = window.windowHandle()
    if handle is None or not hasattr(handle, "safeAreaMargins"):
        return 0
    return int(handle.safeAreaMargins().top())


def hide_window_title(window: QWidget) -> None:
    """Hide the native title text; the traffic lights stay. macOS + pyobjc only."""
    if sys.platform != "darwin" or QGuiApplication.platformName() != "cocoa":
        return
    try:
        objc = importlib.import_module("objc")
        appkit = importlib.import_module("AppKit")
        native = objc.objc_object(c_void_p=int(window.winId())).window()
        native.setTitleVisibility_(appkit.NSWindowTitleHidden)
    except Exception:  # noqa: BLE001 - the title just stays visible
        return
