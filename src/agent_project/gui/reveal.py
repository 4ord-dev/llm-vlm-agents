"""Show the window at opacity 0 and fade it in once its first frame is painted.

A translucent window has no pixels until it has painted; showing it earlier can
flash black. Only macOS needs this; other platforms show at once.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

from agent_project.consts import (
    GUI_REVEAL_FADE_MS,
    GUI_REVEAL_FRAMES,
    GUI_REVEAL_KEY_TIMEOUT_MS,
    GUI_REVEAL_RESTORE_FADE_MS,
    GUI_REVEAL_TIMEOUT_MS,
)
from agent_project.gui import paint_debug
from agent_project.gui.frame_clock import frame_clock
from agent_project.gui.motion import animate

NATIVE_GLASS_PLATFORM = "cocoa"


class FirstFrameReveal(QObject):
    """Opacity 0 on show; after the first paint and a couple of frames, fade to 1."""

    def __init__(
        self,
        window: QWidget,
        armed: bool | None = None,
        key_of: Callable[[], bool] | None = None,
    ) -> None:
        super().__init__(window)
        self._window = window
        self._key_of = key_of or (lambda: True)
        self._waiting_since = 0.0
        self._fade_ms = GUI_REVEAL_FADE_MS
        self._armed = (
            QGuiApplication.platformName() == NATIVE_GLASS_PLATFORM
            if armed is None
            else armed
        ) and not paint_debug.no_reveal()
        self._waiting = False
        self._frames = 0

    def on_show(self) -> None:
        """Hide the pixels (opacity 0) until the first paint has happened."""
        self._begin(GUI_REVEAL_FADE_MS)

    def on_restore(self) -> None:
        """Back from the Dock: the content is still there, so wait only for the key."""
        if self._begin(GUI_REVEAL_RESTORE_FADE_MS):
            self.on_painted()

    def _begin(self, fade_ms: int) -> bool:
        if not self._armed or self._waiting:
            return False
        self._fade_ms = fade_ms
        self._waiting_since = time.monotonic()
        self._waiting = True
        self._frames = 0
        self._set_opacity(0.0)
        QTimer.singleShot(GUI_REVEAL_TIMEOUT_MS, self, self._give_up)
        return True

    def _set_opacity(self, value: float) -> None:
        paint_debug.log(f"reveal: setWindowOpacity({value:.2f})", caller=True)
        self._window.setWindowOpacity(value)

    def on_painted(self) -> None:
        """The window painted: wait the frames, then fade in."""
        if not self._waiting or self._frames:
            return
        self._frames = 1
        frame_clock().subscribe(self._count_frame)

    def _count_frame(self) -> None:
        self._frames += 1
        if self._frames <= GUI_REVEAL_FRAMES:
            return
        waited_ms = (time.monotonic() - self._waiting_since) * 1000
        if not self._key_of() and waited_ms < GUI_REVEAL_KEY_TIMEOUT_MS:
            return
        frame_clock().unsubscribe(self._count_frame)
        self._fade_in()

    def _give_up(self) -> None:
        """Never leave the window invisible if no paint ever arrives."""
        if self._waiting:
            self._finish_wait()
            self._set_opacity(1.0)

    def _finish_wait(self) -> None:
        self._waiting = False
        self._frames = 0

    def _fade_in(self) -> None:
        paint_debug.log("reveal: fade in")
        self._finish_wait()
        animate(
            self._window,
            0.0,
            1.0,
            self._set_opacity,
            self._fade_ms,
            key="reveal",
        )
