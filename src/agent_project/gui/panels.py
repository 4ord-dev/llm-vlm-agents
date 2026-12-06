"""Painted glass surfaces: a window backdrop and rounded translucent panels."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QWidget

from agent_project.gui.theme import TOKENS, qt_color

_SHADOW_STEPS = 6


def paint_backdrop(widget: QWidget, solid: bool) -> None:
    """Fill a window with the dark gradient (or a flat colour when solid)."""
    painter = QPainter(widget)
    if solid:
        painter.fillRect(widget.rect(), qt_color(TOKENS.solid_bg))
        painter.end()
        return
    gradient = QLinearGradient(0, 0, 0, widget.height())
    gradient.setColorAt(0.0, qt_color(TOKENS.bg_top))
    gradient.setColorAt(1.0, qt_color(TOKENS.bg_bottom))
    painter.fillRect(widget.rect(), gradient)
    painter.end()


class GlassPanel(QFrame):
    """Rounded translucent panel with a 1px light stroke and an optional soft shadow.

    The fill is skipped when real glass is drawn behind the panel. The shadow
    is painted into the panel's own margin, never with a graphics effect.
    """

    def __init__(self, radius: int, shadow_px: int = 0, strong: bool = False) -> None:
        super().__init__()
        self._radius = radius
        self._shadow_px = shadow_px
        self._strong = strong
        self._solid = False
        self._native_glass = False
        self._highlight = False
        margin = shadow_px
        self.setContentsMargins(margin, margin, margin, margin)

    def set_solid(self, solid: bool) -> None:
        self._solid = solid
        self.update()

    def set_native_glass(self, active: bool) -> None:
        self._native_glass = active
        self.update()

    def set_highlight(self, on: bool) -> None:
        """Accent outline while files are dragged over the panel."""
        self._highlight = on
        self.update()

    def glass_rect(self) -> QRectF:
        inset = self._shadow_px
        return QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.glass_rect()
        self._paint_shadow(painter, rect)
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)
        if not self._native_glass:
            painter.fillPath(path, self._fill())
        stroke = TOKENS.accent if self._highlight else TOKENS.glass_stroke
        painter.setPen(QPen(qt_color(stroke), 1.0))
        painter.drawPath(path)
        painter.end()

    def _fill(self) -> QColor:
        if self._solid:
            return qt_color(TOKENS.glass_fill_solid)
        return qt_color(TOKENS.glass_fill_strong if self._strong else TOKENS.glass_fill)

    def _paint_shadow(self, painter: QPainter, rect: QRectF) -> None:
        if not self._shadow_px or self._native_glass:
            return
        inside = QPainterPath()
        inside.addRoundedRect(rect, self._radius, self._radius)
        outside = QPainterPath()
        outside.addRect(QRectF(self.rect()))
        painter.save()
        painter.setClipPath(outside.subtracted(inside))
        painter.setPen(Qt.PenStyle.NoPen)
        base = qt_color(TOKENS.shadow)
        for step in range(_SHADOW_STEPS, 0, -1):
            grow = self._shadow_px * step / _SHADOW_STEPS
            color = QColor(base)
            color.setAlpha(base.alpha() // _SHADOW_STEPS)
            painter.setBrush(color)
            painter.drawRoundedRect(
                rect.adjusted(-grow, -grow / 2, grow, grow * 1.5),
                self._radius + grow,
                self._radius + grow,
            )
        painter.restore()
