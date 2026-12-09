"""Painted glass surfaces: a window backdrop and rounded translucent panels."""

from __future__ import annotations

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QWidget

from agent_project.gui import paint_debug
from agent_project.gui.backdrop import BackdropBlur, paint_glass
from agent_project.gui.shadow import shadow_pixmap
from agent_project.gui.theme import TOKENS, qt_color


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


def paint_glass_base(widget: QWidget) -> None:
    """A faint dark veil over native glass, so a re-shown window never flashes black.

    Without it the translucent window has no pixels until the first real paint.
    """
    if paint_debug.no_veil():
        return
    painter = QPainter(widget)
    veil = qt_color(TOKENS.glass_tint)
    veil.setAlpha(TOKENS.glass.glass_base_alpha)
    painter.fillRect(widget.rect(), veil)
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
        self._backdrop: BackdropBlur | None = None
        self._tint_alpha: int | None = None
        margin = shadow_px
        self.setContentsMargins(margin, margin, margin, margin)

    def set_backdrop(
        self,
        backdrop: BackdropBlur,
        downscale: int | None = None,
        passes: int | None = None,
        tint_alpha: int | None = None,
    ) -> None:
        """Blur the chat text scrolling under this panel instead of a flat fill."""
        self._backdrop = backdrop
        self._tint_alpha = tint_alpha
        backdrop.register(self, self.glass_rect, downscale, passes)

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
        if self._backdrop is not None and not self._solid:
            paint_glass(
                painter,
                rect,
                self._radius,
                self._backdrop.pixmap(self),
                TOKENS.accent if self._highlight else self._stroke(),
                self._tint_alpha,
            )
            painter.end()
            return
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)
        if self._strong or not self._native_glass:
            painter.fillPath(path, self._fill())
        stroke = TOKENS.accent if self._highlight else self._stroke()
        painter.setPen(QPen(qt_color(stroke), 1.0))
        painter.drawPath(path)
        painter.end()

    def _fill(self) -> QColor:
        if self._solid:
            return qt_color(TOKENS.glass_fill_solid)
        if self._strong:
            return qt_color(TOKENS.chrome_fill)
        return qt_color(TOKENS.glass_fill)

    def _stroke(self):
        return TOKENS.chrome_stroke if self._strong else TOKENS.glass_stroke

    def _paint_shadow(self, painter: QPainter, rect: QRectF) -> None:
        """One cached blurred shadow, lighter over native glass, clipped outside."""
        if not self._shadow_px:
            return
        scale = TOKENS.glass
        alpha = scale.shadow_alpha // (2 if self._native_glass else 1)
        blur = self._shadow_px
        pixmap = shadow_pixmap(
            round(rect.width()), round(rect.height()), self._radius, blur, alpha
        )
        inside = QPainterPath()
        inside.addRoundedRect(rect, self._radius, self._radius)
        outside = QPainterPath()
        outside.addRect(QRectF(self.rect()))
        painter.save()
        painter.setClipPath(outside.subtracted(inside))
        painter.drawPixmap(
            round(rect.x()) - blur,
            round(rect.y()) - blur + scale.shadow_offset_y,
            pixmap,
        )
        painter.restore()
