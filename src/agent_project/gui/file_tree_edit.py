"""The name field that opens inside a tree row: Enter confirms, Esc cancels."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QFocusEvent, QKeyEvent
from PySide6.QtWidgets import QLineEdit, QWidget

from agent_project.gui.file_tree_consts import EDIT_NAME


class InlineEdit(QLineEdit):
    """Sends `committed` once on Enter or lost focus, `cancelled` on Esc.

    After a refused name the owner calls `rearm` and the edit stays open.
    """

    committed = Signal(str)
    cancelled = Signal()

    def __init__(self, text: str, parent: QWidget) -> None:
        super().__init__(text, parent)
        self.setObjectName(EDIT_NAME)
        self._finished = False

    def rearm(self) -> None:
        """Take commits again and give the field back its focus."""
        self._finished = False
        self.setFocus(Qt.FocusReason.OtherFocusReason)

    def event(self, event: QEvent) -> bool:
        """Esc must reach the field, not a window shortcut that would drop focus."""
        if event.type() == QEvent.Type.ShortcutOverride and isinstance(
            event, QKeyEvent
        ):
            if event.key() == Qt.Key.Key_Escape:
                event.accept()
                return True
        return super().event(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._commit()
            event.accept()
            return
        if key == Qt.Key.Key_Escape:
            self._cancel()
            event.accept()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event: QFocusEvent) -> None:  # noqa: N802
        super().focusOutEvent(event)
        if event.reason() == Qt.FocusReason.PopupFocusReason:
            return
        self._commit()

    def _commit(self) -> None:
        if self._finished:
            return
        self._finished = True
        self.committed.emit(self.text())

    def _cancel(self) -> None:
        if self._finished:
            return
        self._finished = True
        self.cancelled.emit()
