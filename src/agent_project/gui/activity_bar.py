"""A thin shimmering bar for background work, painted by hand, fully rounded."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QLinearGradient, QPainter, QPainterPath, QPaintEvent
from PySide6.QtWidgets import QWidget

from agent_project.consts import (
    GUI_ACTIVITY_BAR_FADE_MS,
    GUI_ACTIVITY_BAR_HEIGHT,
    GUI_ACTIVITY_SHIMMER_SHARE,
    GUI_ACTIVITY_SHIMMER_STEP,
)
from agent_project.gui.frame_clock import frame_clock
from agent_project.gui.motion import animate
from agent_project.gui.theme import TOKENS, qt_color

HEIGHT_KEY = "activity-height"
_FULL = 1.0
_HALF = 0.5


class ActivityBar(QWidget):
    """Grows from nothing to 4 px while work runs, then folds away again."""

    def __init__(self) -> None:
        super().__init__()
        self._level = 0.0
        self._phase = 0.0
        self._active = False
        self._running = False
        self.setFixedHeight(0)
        self.hide()

    @property
    def radius(self) -> float:
        """Half the full height: both ends are round."""
        return GUI_ACTIVITY_BAR_HEIGHT * _HALF

    def is_active(self) -> bool:
        return self._active

    def start(self) -> None:
        self._active = True
        self.show()
        self._run_shimmer(True)
        animate(
            self,
            self._level,
            _FULL,
            self._set_level,
            GUI_ACTIVITY_BAR_FADE_MS,
            key=HEIGHT_KEY,
        )

    def stop(self) -> None:
        self._active = False
        animate(
            self,
            self._level,
            0.0,
            self._set_level,
            GUI_ACTIVITY_BAR_FADE_MS,
            on_done=self._finish,
            key=HEIGHT_KEY,
        )

    def _finish(self) -> None:
        if self._active:
            return
        self._run_shimmer(False)
        self.hide()

    def _run_shimmer(self, run: bool) -> None:
        if run == self._running:
            return
        self._running = run
        clock = frame_clock()
        if run:
            clock.subscribe(self._advance)
            return
        clock.unsubscribe(self._advance)

    def _set_level(self, level: float) -> None:
        self._level = level
        self.setFixedHeight(round(GUI_ACTIVITY_BAR_HEIGHT * level))
        self.update()

    def _advance(self) -> None:
        self._phase = (self._phase + GUI_ACTIVITY_SHIMMER_STEP) % _FULL
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt naming
        if self.height() <= 0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self._level)
        painter.setPen(Qt.PenStyle.NoPen)
        rect = QRectF(self.rect())
        radius = rect.height() * _HALF
        painter.setBrush(qt_color(TOKENS.glass_fill_strong))
        painter.drawRoundedRect(rect, radius, radius)
        painter.setClipPath(self._clip(rect, radius))
        share = GUI_ACTIVITY_SHIMMER_SHARE
        left = (self._phase * (_FULL + share) - share) * rect.width()
        gradient = QLinearGradient(left, 0, left + share * rect.width(), 0)
        accent = qt_color(TOKENS.accent)
        clear = qt_color(TOKENS.accent)
        clear.setAlpha(0)
        gradient.setColorAt(0.0, clear)
        gradient.setColorAt(_HALF, accent)
        gradient.setColorAt(_FULL, clear)
        painter.setBrush(gradient)
        painter.drawRect(rect)

    @staticmethod
    def _clip(rect: QRectF, radius: float):
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        return path
