"""A small message that fades away on its own, with an optional action button."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QLabel, QPushButton, QWidget

from agent_project.consts import (
    GUI_TOAST_ACTION_GAP_PX,
    GUI_TOAST_MARGIN_PX,
    GUI_TOAST_MS,
    GUI_TOAST_UNDO_MS,
)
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
        self._action_call: Callable[[], None] | None = None
        self.action_button = QPushButton(self)
        self.action_button.setObjectName("toast-action")
        self.action_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.action_button.clicked.connect(self._action_clicked)
        self.action_button.hide()
        self.hide()

    def show_message(self, text: str) -> None:
        """A plain message. It lets mouse events through and has no button."""
        self.action_button.hide()
        self.setContentsMargins(0, 0, 0, 0)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._action_call = None
        self._present(text, GUI_TOAST_MS)

    def show_action(self, text: str, label: str, call: Callable[[], None]) -> None:
        """A message with one button, kept longer so there is time to press it."""
        self._action_call = call
        self.action_button.setText(label)
        self.action_button.adjustSize()
        room = self.action_button.width() + GUI_TOAST_ACTION_GAP_PX
        self.setContentsMargins(0, 0, room, 0)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self._present(text, GUI_TOAST_UNDO_MS)
        button = self.action_button
        button.move(
            self.width() - button.width() - GUI_TOAST_ACTION_GAP_PX // 2,
            (self.height() - button.height()) // 2,
        )
        button.show()
        button.raise_()

    def _present(self, text: str, milliseconds: int) -> None:
        self.setText(text)
        self.adjustSize()
        parent = self.parentWidget()
        if parent is not None:
            x = (parent.width() - self.width()) // 2
            y = parent.height() - self.height() - GUI_TOAST_MARGIN_PX
            self.move(max(x, 0), max(y, 0))
        self.raise_()
        fade_in(self)
        self._timer.start(milliseconds)

    def _action_clicked(self) -> None:
        call, self._action_call = self._action_call, None
        self._timer.stop()
        fade_out(self)
        if call is not None:
            call()
