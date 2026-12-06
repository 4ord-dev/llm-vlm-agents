"""Multi-line composer: Enter sends, Shift+Enter adds a line, images paste in."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QKeyEvent
from PySide6.QtWidgets import QPlainTextEdit

from agent_project.consts import GUI_COMPOSER_MAX_LINES, GUI_COMPOSER_PAD_PX

_ENTER_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter)


class Composer(QPlainTextEdit):
    submitted = Signal()
    image_pasted = Signal(QImage)

    def __init__(self) -> None:
        super().__init__()
        self.setTabChangesFocus(True)
        self.document().contentsChanged.connect(self._fit_height)
        self._fit_height()

    def text(self) -> str:
        return self.toPlainText().strip()

    def setText(self, text: str) -> None:  # noqa: N802 - Qt naming
        self.setPlainText(text)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        plain_enter = event.key() in _ENTER_KEYS and not (
            event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        )
        if plain_enter:
            self.submitted.emit()
            return
        super().keyPressEvent(event)

    def canInsertFromMimeData(self, source) -> bool:  # noqa: N802
        return source.hasImage() or super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source) -> None:  # noqa: N802
        if source.hasImage():
            image = source.imageData()
            if isinstance(image, QImage) and not image.isNull():
                self.image_pasted.emit(image)
            return
        super().insertFromMimeData(source)

    def _fit_height(self) -> None:
        blocks = max(self.document().blockCount(), 1)
        lines = min(blocks, GUI_COMPOSER_MAX_LINES)
        scroll = (
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
            if blocks > GUI_COMPOSER_MAX_LINES
            else Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.setVerticalScrollBarPolicy(scroll)
        metrics = self.fontMetrics()
        margins = self.contentsMargins()
        padding = margins.top() + margins.bottom() + 2 * self.frameWidth()
        self.setFixedHeight(
            lines * metrics.lineSpacing() + padding + GUI_COMPOSER_PAD_PX
        )
