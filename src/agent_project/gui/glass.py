"""Optional real glass behind the window. Every path falls back silently.

macOS uses the `glass` extra (pyqt-liquidglass: NSGlassEffectView on macOS 26,
NSVisualEffectView before). Windows asks DWM for a Mica backdrop. Everywhere
else, and whenever anything fails, the window paints its own gradient.
"""

from __future__ import annotations

import ctypes
import importlib
import logging
import os
import sys
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

from agent_project.consts import (
    DWM_BACKDROP_ATTRIBUTE,
    DWM_BACKDROP_MICA,
    GLASS_KIND_ENV,
    GLASS_KIND_GLASS,
    GLASS_KIND_VIBRANCY,
    GLASS_LIBRARY_MODULE,
    GLASS_NATIVE_PLATFORM,
    GLASS_STATUS_ATTACH_FAILED,
    GLASS_STATUS_FALLBACK,
    GLASS_STATUS_MICA,
    GLASS_STATUS_MISSING,
    GLASS_STATUS_NATIVE,
    GLASS_STATUS_OFF_REDUCE,
    GLASS_STATUS_OFF_SETTING,
    GLASS_STATUS_PLATFORM,
    GLASS_STATUS_READY,
    GLASS_STATUS_UNSUPPORTED,
    NS_VIEW_SIZABLE,
    NS_VISUAL_EFFECT_ACTIVE,
    NS_VISUAL_EFFECT_BEHIND_WINDOW,
    NS_VISUAL_EFFECT_UNDER_WINDOW_BACKGROUND,
    NS_WINDOW_ANIMATION_NONE,
    NS_WINDOW_BELOW,
    TRANSLUCENCY_OFF,
)
from agent_project.gui import paint_debug

_LOG = logging.getLogger(__name__)

_REDUCE_TRANSPARENCY_METHOD = "accessibilityDisplayShouldReduceTransparency"
_REDUCE_MOTION_METHOD = "accessibilityDisplayShouldReduceMotion"
_EFFECT_VIEW_MARK = "EffectView"


def _load_library() -> Any | None:
    """The optional glass library, or None when the extra is missing."""
    try:
        return importlib.import_module(GLASS_LIBRARY_MODULE)
    except Exception:  # noqa: BLE001 - a broken optional install must not stop the app
        return None


def _accessibility_flag(method: str) -> bool:
    """A macOS accessibility switch. False elsewhere or when it cannot be read."""
    if sys.platform != "darwin":
        return False
    try:
        appkit = importlib.import_module("AppKit")
        workspace = appkit.NSWorkspace.sharedWorkspace()
        return bool(getattr(workspace, method)())
    except Exception:  # noqa: BLE001 - pyobjc is optional
        return False


def reduce_transparency() -> bool:
    """True when macOS 'Reduce transparency' is on."""
    return _accessibility_flag(_REDUCE_TRANSPARENCY_METHOD)


def reduce_motion() -> bool:
    """True when macOS 'Reduce motion' is on."""
    return _accessibility_flag(_REDUCE_MOTION_METHOD)


def effect_views(root: Any) -> list[Any]:
    """Glass and vibrancy views below `root` (NSVisualEffectView and kin)."""
    found: list[Any] = []
    for view in root.subviews():
        if _EFFECT_VIEW_MARK in type(view).__name__:
            found.append(view)
        found.extend(effect_views(view))
    return found


_STATE_HINTS = ("state", "active", "key", "emphasi")


def keep_effects_active(root: Any) -> int:
    """Vibrancy views follow the window's key state by default, so they draw flat
    grey until the window becomes key. Force them active; returns how many.

    A Liquid Glass view (`NSGlassEffectView`) has no such setting; it is only
    counted when it has one. With the debug switch on, every view is described.
    """
    forced = 0
    for view in effect_views(root):
        settable = hasattr(view, "setState_")
        if paint_debug.enabled():
            hints = [m for m in dir(view) if any(k in m.lower() for k in _STATE_HINTS)]
            paint_debug.log(
                f"glass view {type(view).__name__} setState_={settable} hints={hints}"
            )
        if settable:
            view.setState_(NS_VISUAL_EFFECT_ACTIVE)
            forced += 1
    return forced


def choose_glass_kind(requested: str, glass_class: Any | None) -> str:
    """`glass` (Liquid Glass) or `vibrancy` (an always-active NSVisualEffectView).

    Liquid Glass cannot be kept active when the window is not key, so unless the
    owner asks for it by name, a glass class without `setState_` means vibrancy.
    """
    if requested in (GLASS_KIND_GLASS, GLASS_KIND_VIBRANCY):
        return requested
    if glass_class is not None and not hasattr(glass_class, "setState_"):
        return GLASS_KIND_VIBRANCY
    return GLASS_KIND_GLASS


def _appkit_glass_class() -> Any | None:
    if QGuiApplication.platformName() != GLASS_NATIVE_PLATFORM:
        return None
    try:
        return getattr(importlib.import_module("AppKit"), "NSGlassEffectView", None)
    except Exception:  # noqa: BLE001 - pyobjc is optional
        return None


def native_glass_possible(setting: str) -> bool:
    """Try native glass: Cocoa window system, setting not off, library present."""
    if setting == TRANSLUCENCY_OFF or sys.platform != "darwin":
        return False
    if QGuiApplication.platformName() != GLASS_NATIVE_PLATFORM:
        return False
    if reduce_transparency():
        return False
    return _load_library() is not None


def pyobjc_available() -> bool:
    """True when AppKit can be imported (the minimal fallback path needs it)."""
    try:
        importlib.import_module("AppKit")
        importlib.import_module("objc")
    except Exception:  # noqa: BLE001 - pyobjc is optional
        return False
    return True


def _cocoa_allowed(setting: str) -> str:
    """Why native glass cannot be tried here, or an empty string when it can."""
    if setting == TRANSLUCENCY_OFF:
        return GLASS_STATUS_OFF_SETTING
    if sys.platform != "darwin":
        return GLASS_STATUS_UNSUPPORTED
    platform = QGuiApplication.platformName()
    if platform != GLASS_NATIVE_PLATFORM:
        return GLASS_STATUS_PLATFORM.format(platform=platform)
    if reduce_transparency():
        return GLASS_STATUS_OFF_REDUCE
    return ""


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
        self._blocked = _cocoa_allowed(setting)
        self._library = None if self._blocked else _load_library()
        self._fallback = (
            not self._blocked and self._library is None and pyobjc_available()
        )
        self._fallback_view: Any | None = None
        self._kind = ""
        self._activated = False
        self._early = False
        self.window_active = False

    @property
    def wanted(self) -> bool:
        """True when native glass is expected to work on this machine."""
        return self._library is not None or self._fallback

    def status(self) -> str:
        """One honest line: what the window is doing and, if nothing, why."""
        if self.window_active and self._fallback_view is not None:
            return GLASS_STATUS_FALLBACK
        if self.window_active and sys.platform == "darwin":
            return GLASS_STATUS_NATIVE.format(kind=self._kind or "NSGlassEffectView")
        if self.window_active:
            return GLASS_STATUS_MICA
        if self._blocked:
            return self._blocked
        if self.wanted:
            return GLASS_STATUS_ATTACH_FAILED if self._activated else GLASS_STATUS_READY
        return GLASS_STATUS_MISSING

    def prepare(self, window: QWidget) -> None:
        """Before the first show: make the window translucent. Never shows it."""
        if self.wanted:
            window.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def _prepare_native(self, window: QWidget) -> None:
        """Set the NSWindow flags; the library calls show(), so only once shown."""
        if self._library is None:
            return
        try:
            self._library.prepare_window_for_glass(window, full_size_content=False)
        except Exception:  # noqa: BLE001 - fall back to the painted look
            self._library = None
            self._fallback = pyobjc_available()

    def activate_early(self, window: QWidget) -> bool:
        """Before the first show: build the vibrancy glass once, never shown twice.

        Returns False when the window has no native window yet or the glass
        kind is Liquid Glass; `activate` then does the work after the show.
        """
        paint_debug.log("glass: activate_early start")
        if QGuiApplication.platformName() != GLASS_NATIVE_PLATFORM:
            return False
        if not pyobjc_available():
            return False
        kind = choose_glass_kind(
            os.environ.get(GLASS_KIND_ENV, ""), _appkit_glass_class()
        )
        if kind != GLASS_KIND_VIBRANCY:
            return False
        window.winId()
        if not self._apply_fallback(window):
            paint_debug.log("glass: activate_early found no native window")
            return False
        self.window_active = True
        self._kind = "NSVisualEffectView"
        self._activated = True
        self._early = True
        self._keep_active(window)
        self._no_open_animation(window)
        paint_debug.log("glass: activate_early done")
        return True

    @staticmethod
    def _no_open_animation(window: QWidget) -> None:
        """Our reveal fade replaces the zoom-in; its last frames were flat glass."""
        if paint_debug.no_anim_none():
            return
        try:
            objc = importlib.import_module("objc")
            native = objc.objc_object(c_void_p=int(window.winId())).window()
            native.setAnimationBehavior_(NS_WINDOW_ANIMATION_NONE)
        except Exception:  # noqa: BLE001 - the system animation just stays
            return

    def activate(self, window: QWidget, window_radius: float) -> bool:
        """After the first show: apply glass unless `activate_early` already did.

        Returns True when it applied glass now.
        """
        if self._early:
            return False
        if self._activated:
            _LOG.warning("Glass activated twice; the second call is ignored")
            return False
        self._activated = True
        paint_debug.log("glass: activate start")
        self._prepare_native(window)
        kind = choose_glass_kind(
            os.environ.get(GLASS_KIND_ENV, ""), _appkit_glass_class()
        )
        if kind == GLASS_KIND_VIBRANCY and pyobjc_available():
            self.window_active = self._apply_fallback(window)
            self._kind = "NSVisualEffectView"
            self._keep_active(window)
            return True
        if self._library is None:
            if self._fallback:
                self.window_active = self._apply_fallback(window)
                return True
            self.window_active = (
                apply_windows_backdrop(window)
                if (self._setting != TRANSLUCENCY_OFF)
                else False
            )
            return True
        options = self._library.GlassOptions
        try:
            result = self._library.apply_glass_to_window(
                window, options(corner_radius=window_radius)
            )
        except Exception:  # noqa: BLE001
            result = None
        self.window_active = result is not None
        if not self.window_active:
            return True
        self._kind = self._first_effect_kind(window)
        self._keep_active(window)
        return True

    @staticmethod
    def _keep_active(window: QWidget) -> None:
        paint_debug.log("glass: _keep_active", caller=True)
        if QGuiApplication.platformName() != GLASS_NATIVE_PLATFORM:
            return
        try:
            objc = importlib.import_module("objc")
            native = objc.objc_object(c_void_p=int(window.winId())).window()
            keep_effects_active(native.contentView().superview())
        except Exception:  # noqa: BLE001 - the painted look still works
            return

    def is_key(self, window: QWidget) -> bool:
        """The native window is key. True when it cannot be asked (no Cocoa)."""
        if QGuiApplication.platformName() != GLASS_NATIVE_PLATFORM:
            return True
        try:
            objc = importlib.import_module("objc")
            native = objc.objc_object(c_void_p=int(window.winId())).window()
            return bool(native.isKeyWindow())
        except Exception:  # noqa: BLE001
            return True

    @staticmethod
    def make_key(window: QWidget) -> None:
        """Ask macOS to make the window key now, so its glass is not drawn inactive."""
        if QGuiApplication.platformName() != GLASS_NATIVE_PLATFORM:
            return
        if paint_debug.no_make_key():
            return
        try:
            objc = importlib.import_module("objc")
            appkit = importlib.import_module("AppKit")
            native = objc.objc_object(c_void_p=int(window.winId())).window()
            if appkit.NSApp.isActive() and native.isKeyWindow():
                paint_debug.log("glass: make_key skipped, already key")
                return
            paint_debug.log("glass: make_key", caller=True)
            appkit.NSApp.activateIgnoringOtherApps_(True)
            native.makeKeyAndOrderFront_(None)
        except Exception:  # noqa: BLE001 - the window is simply shown as before
            return

    @staticmethod
    def _first_effect_kind(window: QWidget) -> str:
        if QGuiApplication.platformName() != GLASS_NATIVE_PLATFORM:
            return ""
        try:
            objc = importlib.import_module("objc")
            view = objc.objc_object(c_void_p=int(window.winId()))
            views = effect_views(view.window().contentView())
        except Exception:  # noqa: BLE001
            return ""
        return type(views[0]).__name__ if views else ""

    def _apply_fallback(self, window: QWidget) -> bool:
        """Minimal pyobjc path: a behind-window vibrancy view under the content."""
        paint_debug.log("glass: _apply_fallback")
        try:
            objc = importlib.import_module("objc")
            appkit = importlib.import_module("AppKit")
            view = objc.objc_object(c_void_p=int(window.winId()))
            native = view.window()
            content = native.contentView()
            effect = appkit.NSVisualEffectView.alloc().initWithFrame_(content.bounds())
            effect.setMaterial_(NS_VISUAL_EFFECT_UNDER_WINDOW_BACKGROUND)
            effect.setBlendingMode_(NS_VISUAL_EFFECT_BEHIND_WINDOW)
            effect.setState_(NS_VISUAL_EFFECT_ACTIVE)
            effect.setAutoresizingMask_(NS_VIEW_SIZABLE)
            host = content.superview() or content
            host.addSubview_positioned_relativeTo_(effect, NS_WINDOW_BELOW, content)
            native.setOpaque_(False)
            native.setBackgroundColor_(appkit.NSColor.clearColor())
            if paint_debug.no_shadow():
                native.setHasShadow_(False)
        except Exception:  # noqa: BLE001 - keep the painted gradient
            return False
        self._fallback_view = effect
        return True

    def set_alpha(self, window: QWidget, alpha: float) -> bool:
        """Set alphaValue on the native glass views; False when none were reached."""
        paint_debug.log(f"glass: set_alpha {alpha:.2f}", caller=True)
        if not self.window_active or sys.platform != "darwin":
            return False
        if QGuiApplication.platformName() != GLASS_NATIVE_PLATFORM:
            return False
        if self._fallback_view is not None:
            try:
                self._fallback_view.setAlphaValue_(alpha)
            except Exception:  # noqa: BLE001
                return False
            return True
        try:
            objc = importlib.import_module("objc")
            view = objc.objc_object(c_void_p=int(window.winId()))
            views = effect_views(view.window().contentView())
            for item in views:
                item.setAlphaValue_(alpha)
        except Exception:  # noqa: BLE001 - glass stays as it was
            return False
        return bool(views)


def diagnose_glass(setting: str) -> list[str]:
    """Lines for `--diagnose`: what is installed and what the window would do."""
    controller = GlassController(setting)
    return [
        f"platform: {sys.platform}",
        f"qt platform: {QGuiApplication.platformName()}",
        f"pyqt-liquidglass: {'yes' if _load_library() else 'no'}",
        f"pyobjc: {'yes' if pyobjc_available() else 'no'}",
        f"reduce transparency: {'yes' if reduce_transparency() else 'no'}",
        controller.status(),
    ]
