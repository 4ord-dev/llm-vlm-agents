"""Round send / stop button: colour fades between states, a ring pulses while busy."""

from __future__ import annotations

import time

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

from agent_project.consts import (
    GUI_SEND_BUSY_FADE_MS,
    GUI_SEND_RING_GROW_PX,
    GUI_SEND_RING_PERIOD_MS,
)
from agent_project.gui.animated_button import AnimatedButton
from agent_project.gui.frame_clock import frame_clock
from agent_project.gui.motion import animate, hover_level
from agent_project.gui.theme import TOKENS, qt_color

BUSY_KEY = "send-busy"
_MS_PER_S = 1000


def _mix(start: QColor, end: QColor, level: float) -> QColor:
    return QColor(
        *(
            round(a + (b - a) * level)
            for a, b in zip(start.getRgb(), end.getRgb(), strict=True)
        )
    )


class SendButton(AnimatedButton):
    """White arrow while idle, red square while a run is going."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__()
        self._busy_level = 0.0
        self._ringing = False

    def busy_level(self) -> float:
        return self._busy_level

    def set_busy_state(self, busy: bool) -> None:
        """Fade the fill to red (or back) and run the ring only while busy."""
        if busy:
            self._set_ringing(True)
        animate(
            self,
            self._busy_level,
            1.0 if busy else 0.0,
            self._set_level,
            GUI_SEND_BUSY_FADE_MS,
            on_done=None if busy else lambda: self._set_ringing(False),
            key=BUSY_KEY,
        )

    def _set_ringing(self, ringing: bool) -> None:
        if ringing == self._ringing:
            return
        self._ringing = ringing
        clock = frame_clock()
        if ringing:
            clock.subscribe(self.update)
            return
        clock.unsubscribe(self.update)

    def _set_level(self, level: float) -> None:
        self._busy_level = level
        self.update()

    def _fill(self) -> QColor:
        idle = qt_color(TOKENS.text_primary)
        if not self.isEnabled():
            return qt_color(TOKENS.glass_fill_strong)
        return _mix(idle, qt_color(TOKENS.danger), self._busy_level)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._fill())
        painter.drawEllipse(QRectF(self.rect()))
        hover = hover_level(self)
        if hover > 0 and self.isEnabled():
            shade = QColor(0, 0, 0, round(TOKENS.glass.send_hover_alpha * hover))
            painter.setBrush(shade)
            painter.drawEllipse(QRectF(self.rect()))
        if self._busy_level > 0:
            self._paint_ring(painter)
        painter.end()
        super().paintEvent(event)

    def _paint_ring(self, painter: QPainter) -> None:
        phase = (time.monotonic() * _MS_PER_S % GUI_SEND_RING_PERIOD_MS) / (
            GUI_SEND_RING_PERIOD_MS
        )
        grow = GUI_SEND_RING_GROW_PX * phase
        color = QColor(qt_color(TOKENS.danger))
        color.setAlpha(round(color.alpha() * (1 - phase) * self._busy_level))
        painter.setPen(QPen(color, 1.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QRectF(self.rect()).adjusted(-grow, -grow, grow, grow))
