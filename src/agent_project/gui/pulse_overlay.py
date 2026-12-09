"""The stop button's pulse, drawn on a layer above the composer so nothing clips it."""

from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QObject, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

from agent_project.consts import (
    GUI_SEND_RING_GROW_PX,
    GUI_SEND_RING_PERIOD_MS,
    GUI_SEND_RING_SLACK_PX,
    GUI_SEND_RING_WIDTH,
)
from agent_project.gui.frame_clock import frame_clock
from agent_project.gui.send_button import SendButton
from agent_project.gui.theme import TOKENS, qt_color

_MS_PER_S = 1000
RING_PHASES = (0.0, 0.5)
FOLLOW_EVENTS = frozenset(
    {QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.LayoutRequest}
)


class PulseOverlay(QWidget):
    """Mouse-transparent child of the panel; rings grow out of the send button."""

    def __init__(self, button: SendButton, panel: QWidget) -> None:
        super().__init__(panel)
        self._button = button
        self._running = False
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.hide()
        self._follower = _Follower(self)
        button.installEventFilter(self._follower)
        panel.installEventFilter(self._follower)
        button.ringing_changed.connect(self.set_running)

    def reach(self) -> int:
        """How far the rings may grow past the button, plus a safety slack."""
        return GUI_SEND_RING_GROW_PX + GUI_SEND_RING_SLACK_PX

    def follow_button(self) -> None:
        """Cover the button grown by the ring reach; stay above the panel's content."""
        grow = self.reach()
        self.setGeometry(self._button.geometry().adjusted(-grow, -grow, grow, grow))
        self.raise_()

    def is_running(self) -> bool:
        return self._running

    def set_running(self, running: bool) -> None:
        """Show and animate only while a run is going; the clock stops with it."""
        if running == self._running:
            return
        self._running = running
        clock = frame_clock()
        if running:
            self.follow_button()
            self.show()
            clock.subscribe(self.update)
            return
        clock.unsubscribe(self.update)
        self.hide()

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt naming
        level = self._button.busy_level()
        if level <= 0:
            return
        grow = self.reach()
        base = QRectF(self.rect()).adjusted(grow, grow, -grow, -grow)
        clock = (time.monotonic() * _MS_PER_S % GUI_SEND_RING_PERIOD_MS) / (
            GUI_SEND_RING_PERIOD_MS
        )
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for shift in RING_PHASES:
            phase = (clock + shift) % 1.0
            colour = QColor(qt_color(TOKENS.danger))
            colour.setAlpha(round(colour.alpha() * (1 - phase) * level))
            painter.setPen(QPen(colour, GUI_SEND_RING_WIDTH))
            spread = GUI_SEND_RING_GROW_PX * phase
            painter.drawEllipse(base.adjusted(-spread, -spread, spread, spread))
        painter.end()


class _Follower(QObject):
    """Keeps the overlay glued to the button when the layout moves it."""

    def __init__(self, overlay: PulseOverlay) -> None:
        super().__init__(overlay)
        self._overlay = overlay

    def eventFilter(self, _watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() in FOLLOW_EVENTS and self._overlay.is_running():
            self._overlay.follow_button()
        return False
