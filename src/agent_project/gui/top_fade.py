"""A short gradient at the window's very top edge, painted once, not an effect."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import QWidget

from agent_project.gui.theme import TOKENS


class TopFade(QWidget):
    """Lets messages dissolve under the top bar; clicks pass through."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt naming
        base = TOKENS.bg_top
        solid = QColor(base[0], base[1], base[2], TOKENS.glass.top_fade_alpha)
        clear = QColor(base[0], base[1], base[2], 0)
        gradient = QLinearGradient(0, 0, 0, self.height())
        gradient.setColorAt(0.0, solid)
        gradient.setColorAt(1.0, clear)
        painter = QPainter(self)
        painter.fillRect(self.rect(), gradient)
        painter.end()
