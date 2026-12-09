"""Rings around the microphone button that follow how loud the owner is speaking."""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

from agent_project.consts import (
    GUI_SEND_RING_WIDTH,
    VOICE_ATTACK_MS,
    VOICE_LEVEL_FULL_RMS,
    VOICE_RELEASE_MS,
    VOICE_RING_COUNT,
    VOICE_RING_REACH_PX,
)
from agent_project.gui import motion
from agent_project.gui.frame_clock import frame_clock
from agent_project.gui.pulse_overlay import Follower
from agent_project.gui.theme import TOKENS, qt_color
from agent_project.voice import VoiceState

MS_PER_S = 1000
STILL_LEVEL = 0.5
MIN_ALPHA_SHARE = 0.25


def loudness(rms: float) -> float:
    """0..1 from an RMS value; a square root so quiet speech is still visible."""
    return min(math.sqrt(max(rms, 0.0) / VOICE_LEVEL_FULL_RMS), 1.0)


def follow(level: float, target: float, seconds: float) -> float:
    """Move `level` toward `target`: fast up (attack), slower down (release)."""
    tau_ms = VOICE_ATTACK_MS if target > level else VOICE_RELEASE_MS
    return level + (target - level) * (1 - math.exp(-seconds * MS_PER_S / tau_ms))


class MicLevelOverlay(QWidget):
    """Mouse-transparent child of the panel. Runs only while listening."""

    def __init__(self, button: QWidget, panel: QWidget) -> None:
        super().__init__(panel)
        self._button = button
        self._running = False
        self._target = 0.0
        self._level = 0.0
        self._last = time.monotonic()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.hide()
        self._follower = Follower(self)
        button.installEventFilter(self._follower)
        panel.installEventFilter(self._follower)

    def reach(self) -> int:
        return VOICE_RING_REACH_PX

    def level(self) -> float:
        return self._level

    def is_running(self) -> bool:
        return self._running

    def follow_button(self) -> None:
        grow = self.reach()
        self.setGeometry(self._button.geometry().adjusted(-grow, -grow, grow, grow))
        self.raise_()

    def set_level(self, rms: float) -> None:
        """The newest loudness from the recorder (any thread's queued signal)."""
        self._target = loudness(rms)

    def on_state(self, state: str) -> None:
        """Rings exist only while listening; the clock stops with them."""
        running = state == VoiceState.LISTENING.value
        if running == self._running:
            return
        self._running = running
        clock = frame_clock()
        if running:
            self._level, self._target = 0.0, 0.0
            self._last = time.monotonic()
            self.follow_button()
            self.show()
            if not motion.is_still():
                clock.subscribe(self._frame)
            return
        if not motion.is_still():
            clock.unsubscribe(self._frame)
        self.hide()

    def _frame(self) -> None:
        now = time.monotonic()
        self._level = follow(self._level, self._target, now - self._last)
        self._last = now
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt naming
        level = STILL_LEVEL if motion.is_still() else self._level
        grow = self.reach()
        base = QRectF(self.rect()).adjusted(grow, grow, -grow, -grow)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for index in range(VOICE_RING_COUNT):
            share = (index + 1) / VOICE_RING_COUNT
            colour = QColor(self._ring_colour())
            colour.setAlpha(
                round(colour.alpha() * level * (1 - share * (1 - MIN_ALPHA_SHARE)))
            )
            painter.setPen(QPen(colour, GUI_SEND_RING_WIDTH))
            spread = grow * level * share
            painter.drawEllipse(base.adjusted(-spread, -spread, spread, spread))
        painter.end()

    @staticmethod
    def _ring_colour() -> QColor:
        return qt_color(TOKENS.accent)
