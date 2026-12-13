"""The nudge shown when someone types into a file that is only being read.

The mode button pulses twice and a small glass hint appears below it. It fades
after a few seconds or when clicked. With reduced motion the button gets a
steady ring instead of a pulse, and the hint still shows.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QEasingCurve, QPoint, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QMouseEvent, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import QLabel, QWidget

from agent_project.gui.glass_pill import GlassPill
from agent_project.gui.motion import animate, fade_in, fade_out, is_still
from agent_project.gui.theme import TOKENS, pill_radius, qt_color
from agent_project.gui.viewer_consts import (
    MODE_HINT_MS,
    MODE_HINT_NAME,
    MODE_HINT_TEXT,
    MODE_PULSE_COUNT,
    MODE_PULSE_KEY,
    MODE_PULSE_MS,
)

STROKE_WIDTH = 1.0
EVEN_DIVISOR = 2


class ModeHint(QLabel):
    """One per window. `attempt` starts it; a hint that is showing is not restarted."""

    clicked = Signal()

    def __init__(self, window: QWidget, pill: GlassPill) -> None:
        super().__init__(MODE_HINT_TEXT, window)
        self.setObjectName(MODE_HINT_NAME)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._pill = pill
        self._active = False
        self.pulse_animation = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(MODE_HINT_MS)
        self._timer.timeout.connect(self.dismiss)
        self.hide()

    def active(self) -> bool:
        return self._active

    def attempt(self) -> None:
        """Someone tried to edit in Reading mode: pulse the button, show the hint."""
        if self._active:
            return
        self._active = True
        self._place()
        self.raise_()
        fade_in(self)
        self._pulse()
        self._timer.start()

    def dismiss(self) -> None:
        """Fade the hint away and calm the button."""
        if not self._active:
            return
        self._active = False
        self._timer.stop()
        self._pill.set_highlighted(False)
        self._pill.set_pulse(0.0)
        fade_out(self)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        event.accept()
        self.dismiss()
        self.clicked.emit()

    def radius(self) -> int:
        """Corner radius: always half the height, so the ends are round."""
        return pill_radius(self.height())

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt naming
        """Text plus spacing padding; the height is even so radius is height / 2."""
        metrics = self.fontMetrics()
        pad = TOKENS.spacing
        height = metrics.height() + 2 * pad.xs
        height += height % EVEN_DIVISOR
        return QSize(metrics.horizontalAdvance(self.text()) + 2 * pad.md, height)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt naming
        return self.sizeHint()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(qt_color(TOKENS.chrome_stroke), STROKE_WIDTH)
        half = pen.widthF() / 2
        path = QPainterPath()
        path.addRoundedRect(
            QRectF(self.rect()).adjusted(half, half, -half, -half),
            self.radius(),
            self.radius(),
        )
        painter.fillPath(path, qt_color(TOKENS.chrome_fill))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(pen)
        painter.drawPath(path)
        painter.end()
        super().paintEvent(event)

    def _place(self) -> None:
        window = self.parentWidget()
        self.adjustSize()
        below = QPoint(0, self._pill.height() + TOKENS.spacing.xs)
        anchor = self._pill.mapTo(window, below)
        right = anchor.x() + self._pill.width()
        self.move(max(right - self.width(), 0), anchor.y())

    def _pulse(self) -> None:
        if is_still():
            self.pulse_animation = None
            self._pill.set_highlighted(True)
            return
        self.pulse_animation = animate(
            self._pill,
            0.0,
            1.0,
            self._set_level,
            MODE_PULSE_MS * MODE_PULSE_COUNT,
            key=MODE_PULSE_KEY,
            easing=QEasingCurve.Type.Linear,
        )

    def _set_level(self, progress: float) -> None:
        """Two bumps over the whole run: sin squared, once per pulse."""
        self._pill.set_pulse(math.sin(math.pi * MODE_PULSE_COUNT * progress) ** 2)
