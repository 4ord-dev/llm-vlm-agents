"""`AGENTIC_DEBUG_PAINT=1`: timestamped window show, state and paint events.

`AGENTIC_NO_BACKDROP` and `AGENTIC_NO_VEIL` switch one painted layer off each,
to find which one flashes black when the window is shown.
`AGENTIC_NO_REVEAL` keeps the window opacity untouched; `AGENTIC_NO_PREWARM`
skips the delayed voice prewarm.
"""

from __future__ import annotations

import importlib
import os
import sys
import time

from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtGui import QGuiApplication

from agent_project.consts import (
    GUI_DEBUG_PAINT_ENV,
    GUI_NATIVE_RESTORE_SPAN_MS,
    GUI_NATIVE_SAMPLE_MS,
    GUI_NATIVE_SAMPLE_SPAN_MS,
    GUI_NO_ANIM_NONE_ENV,
    GUI_NO_BACKDROP_ENV,
    GUI_NO_GLASS_SLEEP_ENV,
    GUI_NO_MAKE_KEY_ENV,
    GUI_NO_PREWARM_ENV,
    GUI_NO_RESTORE_HOOKS_ENV,
    GUI_NO_REVEAL_ENV,
    GUI_NO_SHADOW_ENV,
    GUI_NO_VEIL_ENV,
    GUI_RESTORE_PREFIX_SPAN_MS,
    NATIVE_APP_NOTIFICATIONS,
    NATIVE_DID_DEMINIATURIZE,
    NATIVE_DID_MINIATURIZE,
    NATIVE_WINDOW_NOTIFICATIONS,
)

_started = time.perf_counter()
_restore = {"at": None, "miniaturized": False}


def enabled() -> bool:
    return bool(os.environ.get(GUI_DEBUG_PAINT_ENV))


def _caller() -> str:
    """` <- file:line func` of the first frame outside this module."""
    frame = sys._getframe(1)
    while frame is not None and frame.f_code.co_filename == __file__:
        frame = frame.f_back
    if frame is None:
        return ""
    name = os.path.basename(frame.f_code.co_filename)
    return f" <- {name}:{frame.f_lineno} {frame.f_code.co_name}"


def log(what: str, caller: bool = False) -> None:
    """Print one line with the milliseconds since the process started.

    Lines within a short span after a Dock restore carry `(+N ms restore)`.
    """
    if not enabled():
        return
    now = time.perf_counter()
    elapsed = (now - _started) * 1000
    since = None if _restore["at"] is None else (now - _restore["at"]) * 1000
    prefix = (
        f"(+{since:.0f} ms restore) "
        if since is not None and since <= GUI_RESTORE_PREFIX_SPAN_MS
        else ""
    )
    suffix = _caller() if caller else ""
    print(
        f"[paint] {elapsed:9.1f} ms  {prefix}{what}{suffix}",
        file=sys.stderr,
        flush=True,
    )


def switched_off(name: str) -> bool:
    """True when the env switch `name` is set (a layer is disabled for bisecting)."""
    return bool(os.environ.get(name))


def no_backdrop() -> bool:
    return switched_off(GUI_NO_BACKDROP_ENV)


def no_veil() -> bool:
    return switched_off(GUI_NO_VEIL_ENV)


def no_reveal() -> bool:
    return switched_off(GUI_NO_REVEAL_ENV)


def no_glass_sleep() -> bool:
    return switched_off(GUI_NO_GLASS_SLEEP_ENV)


def no_restore_hooks() -> bool:
    return switched_off(GUI_NO_RESTORE_HOOKS_ENV)


def no_shadow() -> bool:
    return switched_off(GUI_NO_SHADOW_ENV)


def no_make_key() -> bool:
    return switched_off(GUI_NO_MAKE_KEY_ENV)


def no_anim_none() -> bool:
    return switched_off(GUI_NO_ANIM_NONE_ENV)


def no_prewarm() -> bool:
    return switched_off(GUI_NO_PREWARM_ENV)


def log_native(window) -> None:
    """NSWindow alpha and opacity, and the glass views' alpha (macOS only)."""
    if not enabled() or QGuiApplication.platformName() != "cocoa":
        return
    try:
        objc = importlib.import_module("objc")
        native = objc.objc_object(c_void_p=int(window.winId())).window()
        views = [
            round(float(view.alphaValue()), 2)
            for view in native.contentView().superview().subviews()
            if hasattr(view, "alphaValue")
        ]
        log(
            f"native alphaValue={native.alphaValue():.2f} "
            f"isOpaque={bool(native.isOpaque())} views={views}"
        )
    except Exception as error:  # noqa: BLE001 - debugging aid only
        log(f"native state unavailable: {error}")


def _try(call, default=None):
    try:
        return call()
    except Exception:  # noqa: BLE001 - debugging aid only
        return default


def _flag(call) -> bool | None:
    return _try(lambda: bool(call()))


def _level(call) -> float | None:
    return _try(lambda: round(float(call()), 2))


def _layer_opacity(view) -> float | None:
    layer = _try(lambda: view.layer())
    return None if layer is None else _level(lambda: layer.opacity())


def _describe_view(view) -> str:
    layer = _try(lambda: view.layer())
    frame = _try(lambda: view.frame())
    size = "?" if frame is None else f"{frame.size.width:.0f}x{frame.size.height:.0f}"
    contents = None if layer is None else _try(lambda: layer.contents() is not None)
    return (
        f"{type(view).__name__}(alpha={_level(lambda: view.alphaValue())},"
        f"state={_try(lambda: view.state())},hidden={_flag(lambda: view.isHidden())},"
        f"material={_try(lambda: view.material())},"
        f"blending={_try(lambda: view.blendingMode())},"
        f"emphasized={_flag(lambda: view.isEmphasized())},"
        f"layer_opacity={_layer_opacity(view)},contents={contents},frame={size})"
    )


def _native_snapshot(window) -> str:
    """One line with everything that could change how the glass looks."""
    glass = importlib.import_module("agent_project.gui.glass")
    objc = importlib.import_module("objc")
    native = objc.objc_object(c_void_p=int(window.winId())).window()
    content = native.contentView()
    views = [_describe_view(view) for view in glass.effect_views(content.superview())]
    appkit = _try(lambda: importlib.import_module("AppKit"))
    app_active = _flag(lambda: appkit.NSApp.isActive()) if appkit else None
    return (
        f"key={bool(native.isKeyWindow())} main={_flag(lambda: native.isMainWindow())} "
        f"app_active={app_active} visible={bool(native.isVisible())} "
        f"opaque={bool(native.isOpaque())} alpha={native.alphaValue():.2f} "
        f"shadow={bool(native.hasShadow())} occlusion={native.occlusionState()} "
        f"content=0x{content.hash():x} subviews={len(content.subviews())} "
        f"content_layer_opacity={_layer_opacity(content)} "
        f"content_alpha={_level(lambda: content.alphaValue())} "
        f"background={native.backgroundColor()} views={views}"
    )


def log_native_timeline(
    window, reason: str = "show", span_ms: int = GUI_NATIVE_SAMPLE_SPAN_MS
) -> None:
    """Sample the native window every few ms after a show; print only changes.

    Finds out why the glass goes flat for a moment after the open animation
    (macOS, debug only).
    """
    if not enabled() or QGuiApplication.platformName() != "cocoa":
        return
    state = {"last": "", "elapsed": 0}
    timer = QTimer(window)

    def sample() -> None:
        state["elapsed"] += GUI_NATIVE_SAMPLE_MS
        if state["elapsed"] > span_ms:
            timer.stop()
            timer.deleteLater()
            return
        try:
            now = _native_snapshot(window)
        except Exception as error:  # noqa: BLE001 - debugging aid only
            now = f"unavailable: {error}"
        if now != state["last"]:
            state["last"] = now
            log(f"sample[{reason}] +{state['elapsed']} ms: {now}")

    timer.timeout.connect(sample)
    timer.start(GUI_NATIVE_SAMPLE_MS)


_LOGGED_EVENTS = {
    QEvent.Type.Show: "Show",
    QEvent.Type.Hide: "Hide",
    QEvent.Type.Resize: "Resize",
    QEvent.Type.Move: "Move",
    QEvent.Type.WindowStateChange: "WindowStateChange",
    QEvent.Type.WindowActivate: "WindowActivate",
    QEvent.Type.WindowDeactivate: "WindowDeactivate",
    QEvent.Type.ScreenChangeInternal: "ScreenChangeInternal",
}


class ExposeLogger(QObject):
    """Logs the platform window's events (when the OS shows the pixels)."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        kind = event.type()
        if kind == QEvent.Type.Expose:
            if _restore["miniaturized"]:
                _restore["miniaturized"] = False
                log("restore expose")
            region = _try(lambda: event.region().boundingRect().size().toTuple())
            exposed = _try(lambda: watched.isExposed())
            log(f"expose exposed={exposed} region={region}")
            log_native(self.parent())
        elif kind in _LOGGED_EVENTS:
            log(f"window event {_LOGGED_EVENTS[kind]}")
        return False


class NativeLedger:
    """NSNotificationCenter observers that log the window's native life."""

    def __init__(self, window, native, center) -> None:
        self._window = window
        self._native = native
        self._center = center
        self._tokens: list[object] = []

    def install(self) -> None:
        for name in NATIVE_WINDOW_NOTIFICATIONS:
            self._observe(name, self._native)
        for name in NATIVE_APP_NOTIFICATIONS:
            self._observe(name, None)

    def _observe(self, name: str, source) -> None:
        def handler(_notification, name: str = name) -> None:
            self._on(name)

        self._tokens.append(
            self._center.addObserverForName_object_queue_usingBlock_(
                name, source, None, handler
            )
        )

    def _on(self, name: str) -> None:
        if name == NATIVE_DID_MINIATURIZE:
            _restore["miniaturized"] = True
        if name == NATIVE_DID_DEMINIATURIZE:
            _restore["at"] = time.perf_counter()
        native = self._native
        log(
            f"native {name} occlusion={_try(lambda: native.occlusionState())} "
            f"key={_try(lambda: bool(native.isKeyWindow()))} "
            f"miniaturized={_try(lambda: bool(native.isMiniaturized()))}"
        )
        if name == NATIVE_DID_DEMINIATURIZE:
            log_native_timeline(
                self._window, "restore", span_ms=GUI_NATIVE_RESTORE_SPAN_MS
            )


def install_native_ledger(window, center=None, native=None) -> NativeLedger | None:
    """Observe the NSWindow's notifications; debug only, macOS only."""
    if not enabled():
        return None
    if center is None:
        if QGuiApplication.platformName() != "cocoa":
            return None
        try:
            objc = importlib.import_module("objc")
            foundation = importlib.import_module("Foundation")
            native = objc.objc_object(c_void_p=int(window.winId())).window()
            center = foundation.NSNotificationCenter.defaultCenter()
        except Exception as error:  # noqa: BLE001 - debugging aid only
            log(f"native ledger unavailable: {error}")
            return None
    ledger = NativeLedger(window, native, center)
    ledger.install()
    window._native_ledger = ledger
    return ledger
