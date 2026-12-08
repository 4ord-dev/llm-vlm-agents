"""A push button whose hover fill fades in and out instead of switching."""

from __future__ import annotations

from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import QPushButton

from agent_project.gui.icons import icon_pixmap
from agent_project.gui.motion import hover_fade, hover_level
from agent_project.gui.theme import TOKENS, pill_radius, qt_color


class AnimatedButton(QPushButton):
    """Round chrome button: hover fades, press dims, checked state stays in QSS."""

    def __init__(self) -> None:
        super().__init__()
        hover_fade(self)
        self._locked = False

    def set_locked(self, locked: bool) -> None:
        """Show a small padlock in the corner while a feature is off."""
        self._locked = locked
        self.update()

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
        if self._locked:
            self._paint_lock()

    def _paint_lock(self) -> None:
        size = TOKENS.layout.badge
        pixmap = icon_pixmap("lock", TOKENS.text_muted, size)
        painter = QPainter(self)
        painter.drawPixmap(self.width() - size, self.height() - size, pixmap)
        painter.end()
