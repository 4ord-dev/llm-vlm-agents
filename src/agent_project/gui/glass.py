"""Optional real glass behind the window. Every path falls back silently.

macOS uses the `glass` extra (pyqt-liquidglass: NSGlassEffectView on macOS 26,
NSVisualEffectView before). Windows asks DWM for a Mica backdrop. Everywhere
else, and whenever anything fails, the window paints its own gradient.
"""

from __future__ import annotations

import ctypes
import importlib
import sys
from typing import Any

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

from agent_project.consts import (
    DWM_BACKDROP_ATTRIBUTE,
    DWM_BACKDROP_MICA,
    GLASS_LIBRARY_MODULE,
    GLASS_NATIVE_PLATFORM,
    TRANSLUCENCY_OFF,
)

_REDUCE_TRANSPARENCY_METHOD = "accessibilityDisplayShouldReduceTransparency"


def _load_library() -> Any | None:
    """The optional glass library, or None when the extra is missing."""
    try:
        return importlib.import_module(GLASS_LIBRARY_MODULE)
    except Exception:  # noqa: BLE001 - a broken optional install must not stop the app
        return None


def reduce_transparency() -> bool:
    """True when macOS 'Reduce transparency' is on. False when it cannot be read."""
    if sys.platform != "darwin":
        return False
    try:
        appkit = importlib.import_module("AppKit")
        workspace = appkit.NSWorkspace.sharedWorkspace()
        return bool(getattr(workspace, _REDUCE_TRANSPARENCY_METHOD)())
    except Exception:  # noqa: BLE001 - pyobjc is optional
        return False


def native_glass_possible(setting: str) -> bool:
    """Try native glass: Cocoa window system, setting not off, library present."""
    if setting == TRANSLUCENCY_OFF or sys.platform != "darwin":
        return False
    if QGuiApplication.platformName() != GLASS_NATIVE_PLATFORM:
        return False
    if reduce_transparency():
        return False
    return _load_library() is not None


def apply_windows_backdrop(window: QWidget) -> bool:
    """Ask Windows 11 DWM for a Mica backdrop. False elsewhere or on failure."""
    if sys.platform != "win32":
        return False
    try:
        value = ctypes.c_int(DWM_BACKDROP_MICA)
        result = ctypes.windll.dwmapi.DwmSetWindowAttribute(  # type: ignore[attr-defined]
            int(window.winId()),
            DWM_BACKDROP_ATTRIBUTE,
            ctypes.byref(value),
            ctypes.sizeof(value),
        )
    except Exception:  # noqa: BLE001 - older Windows has no such attribute
        return False
    return result == 0


class GlassController:
    """Applies glass to the window and chosen panels, and remembers what worked."""

    def __init__(self, setting: str) -> None:
        self._setting = setting
        self._library = _load_library() if native_glass_possible(setting) else None
        self._panels: list[tuple[QWidget, float]] = []
        self.window_active = False
        self.panel_active: dict[int, bool] = {}

    @property
    def wanted(self) -> bool:
        """True when native glass is expected to work on this machine."""
        return self._library is not None

    def prepare(self, window: QWidget) -> None:
        """Before the first show: make the window able to show glass."""
        if self._library is None:
            return
        try:
            self._library.prepare_window_for_glass(window, full_size_content=False)
        except Exception:  # noqa: BLE001 - fall back to the painted look
            self._library = None

    def attach(self, widget: QWidget, radius: float) -> None:
        """Register a panel that should get its own glass layer."""
        self._panels.append((widget, radius))

    def activate(self, window: QWidget, window_radius: float) -> None:
        """After the first show: apply glass to the window and the panels."""
        if self._library is None:
            self.window_active = (
                apply_windows_backdrop(window)
                if (self._setting != TRANSLUCENCY_OFF)
                else False
            )
            return
        options = self._library.GlassOptions
        try:
            result = self._library.apply_glass_to_window(
                window, options(corner_radius=window_radius)
            )
        except Exception:  # noqa: BLE001
            result = None
        self.window_active = result is not None
        if not self.window_active:
            return
        for widget, radius in self._panels:
            self.panel_active[id(widget)] = self._apply_panel(widget, options, radius)

    def _apply_panel(self, widget: QWidget, options: Any, radius: float) -> bool:
        try:
            result = self._library.apply_glass_to_widget(
                widget, options(corner_radius=radius)
            )
        except Exception:  # noqa: BLE001
            return False
        return result is not None
