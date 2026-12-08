"""A small non-modal message that fades away on its own."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QLabel, QWidget

from agent_project.consts import GUI_TOAST_MARGIN_PX, GUI_TOAST_MS
from agent_project.gui.motion import fade_in, fade_out


class Toast(QLabel):
    """Floats near the bottom of its parent window. Never steals focus."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(lambda: fade_out(self))
        self.hide()

    def show_message(self, text: str) -> None:
        self.setText(text)
        self.adjustSize()
        parent = self.parentWidget()
        if parent is not None:
            x = (parent.width() - self.width()) // 2
            y = parent.height() - self.height() - GUI_TOAST_MARGIN_PX
            self.move(max(x, 0), max(y, 0))
        self.raise_()
        fade_in(self)
        self._timer.start(GUI_TOAST_MS)
