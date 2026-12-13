"""A pill button that blurs the chat text scrolling under it."""

from __future__ import annotations

from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QPushButton

from agent_project.gui.backdrop import BackdropBlur, paint_glass
from agent_project.gui.theme import TOKENS, pill_radius


class GlassPill(QPushButton):
    """Paints blur + tint + stroke itself; the style sheet only draws the text."""

    def __init__(self, text: str = "") -> None:
        super().__init__(text)
        self.setObjectName("pill")
        self._backdrop: BackdropBlur | None = None
        self._solid = False

    def set_backdrop(self, backdrop: BackdropBlur) -> None:
        self._backdrop = backdrop
        backdrop.register(self, self._glass_rect)
        self._restyle()

    def set_solid(self, solid: bool) -> None:
        self._solid = solid
        self._restyle()

    def _active(self) -> bool:
        return self._backdrop is not None and not self._solid

    def _restyle(self) -> None:
        self.setProperty("backdrop", self._active())
        style = self.style()
        style.unpolish(self)
        style.polish(self)
        self.update()

    def _glass_rect(self) -> QRectF:
        return QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if self._active():
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            paint_glass(
                painter,
                self._glass_rect(),
                pill_radius(self.height()),
                self._backdrop.pixmap(self),
                TOKENS.chrome_stroke,
                TOKENS.glass.pill_tint,
            )
            painter.end()
        super().paintEvent(event)
