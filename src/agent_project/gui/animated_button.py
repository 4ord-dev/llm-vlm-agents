"""A push button whose hover fill fades in and out instead of switching."""

from __future__ import annotations

from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import QPushButton

from agent_project.gui.motion import hover_fade, hover_level
from agent_project.gui.theme import TOKENS, pill_radius, qt_color


class AnimatedButton(QPushButton):
    """Round chrome button: hover fades, press dims, checked state stays in QSS."""

    def __init__(self) -> None:
        super().__init__()
        hover_fade(self)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        level = hover_level(self)
        if level > 0 and self.isEnabled():
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            fill = QColor(qt_color(TOKENS.hover_fill))
            fill.setAlpha(round(fill.alpha() * level))
            painter.setPen(QColor(0, 0, 0, 0))
            painter.setBrush(fill)
            radius = pill_radius(self.height())
            painter.drawRoundedRect(self.rect(), radius, radius)
            painter.end()
        super().paintEvent(event)
