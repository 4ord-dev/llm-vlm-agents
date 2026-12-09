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
    GUI_NATIVE_SAMPLE_MS,
    GUI_NATIVE_SAMPLE_SPAN_MS,
    GUI_NO_ANIM_NONE_ENV,
    GUI_NO_BACKDROP_ENV,
    GUI_NO_MAKE_KEY_ENV,
    GUI_NO_PREWARM_ENV,
    GUI_NO_REVEAL_ENV,
    GUI_NO_VEIL_ENV,
)

_started = time.perf_counter()


def enabled() -> bool:
    return bool(os.environ.get(GUI_DEBUG_PAINT_ENV))


def log(what: str) -> None:
    """Print one line with the milliseconds since the process started."""
    if not enabled():
        return
    elapsed = (time.perf_counter() - _started) * 1000
    print(f"[paint] {elapsed:9.1f} ms  {what}", file=sys.stderr, flush=True)


def switched_off(name: str) -> bool:
    """True when the env switch `name` is set (a layer is disabled for bisecting)."""
    return bool(os.environ.get(name))


def no_backdrop() -> bool:
    return switched_off(GUI_NO_BACKDROP_ENV)


def no_veil() -> bool:
    return switched_off(GUI_NO_VEIL_ENV)


def no_reveal() -> bool:
    return switched_off(GUI_NO_REVEAL_ENV)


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


def _native_snapshot(window) -> str:
    """One line with everything that could change how the glass looks."""
    glass = importlib.import_module("agent_project.gui.glass")
    objc = importlib.import_module("objc")
    native = objc.objc_object(c_void_p=int(window.winId())).window()
    content = native.contentView()
    views = []
    for view in glass.effect_views(content.superview()):
        state = view.state() if hasattr(view, "state") else "n/a"
        frame = view.frame()
        views.append(
            f"{type(view).__name__}(alpha={float(view.alphaValue()):.2f},"
            f"state={state},hidden={bool(view.isHidden())},"
            f"frame={frame.size.width:.0f}x{frame.size.height:.0f})"
        )
    return (
        f"key={bool(native.isKeyWindow())} visible={bool(native.isVisible())} "
        f"opaque={bool(native.isOpaque())} alpha={native.alphaValue():.2f} "
        f"shadow={bool(native.hasShadow())} occlusion={native.occlusionState()} "
        f"content=0x{content.hash():x} subviews={len(content.subviews())} "
        f"background={native.backgroundColor()} views={views}"
    )


def log_native_timeline(window, reason: str = "show") -> None:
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
        if state["elapsed"] > GUI_NATIVE_SAMPLE_SPAN_MS:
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


class ExposeLogger(QObject):
    """Logs the platform window's expose events (when the OS shows the pixels)."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Expose:
            log("expose")
            log_native(self.parent())
        return False
