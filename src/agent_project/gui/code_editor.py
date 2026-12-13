"""The monospace text box of the file viewer: reads, and edits when asked."""

from __future__ import annotations

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import (
    QFontDatabase,
    QKeyEvent,
    QPainter,
    QPaintEvent,
    QTextBlock,
)
from PySide6.QtWidgets import QFrame, QPlainTextEdit, QWidget

from agent_project.gui.theme import TOKENS, qt_color
from agent_project.gui.viewer_consts import TAB_SPACES

BARE_STYLE = "background: transparent; border: none;"
READING_FLAGS = (
    Qt.TextInteractionFlag.TextSelectableByMouse
    | Qt.TextInteractionFlag.TextSelectableByKeyboard
    | Qt.TextInteractionFlag.LinksAccessibleByMouse
)
_TAB_BLOCKERS = (
    Qt.KeyboardModifier.ControlModifier
    | Qt.KeyboardModifier.AltModifier
    | Qt.KeyboardModifier.MetaModifier
)
TAB_CHARACTER = "\t"
_BOM = "\ufeff"


def buffer_text(raw: str) -> str:
    """What the editor holds: no BOM and `\\n` endings. Saving puts them back."""
    return raw.removeprefix(_BOM).replace("\r\n", "\n").replace("\r", "\n")


class LineGutter(QWidget):
    """A strip beside the text that shows line numbers. It is not in the document."""

    def __init__(self, editor: CodeEditor) -> None:
        super().__init__(editor)
        self._editor = editor
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt naming
        self._editor.paint_line_numbers(self, event.rect())


class CodeEditor(QPlainTextEdit):
    """Plain text, no wrapping. Tab inserts spaces unless the file uses tabs."""

    def __init__(self) -> None:
        super().__init__()
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet(BARE_STYLE)
        self.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._tab_text = " " * TAB_SPACES
        self._numbered = False
        self._gutter = LineGutter(self)
        self._gutter.hide()
        self.blockCountChanged.connect(self._fit_gutter)
        self.updateRequest.connect(self._scroll_gutter)
        self.set_editing(False)

    def gutter(self) -> LineGutter:
        return self._gutter

    def line_numbers_on(self) -> bool:
        return self._numbered

    def set_line_numbers(self, on: bool) -> None:
        """Show or hide the gutter. The document and a copy never change."""
        self._numbered = on
        self._gutter.setVisible(on)
        self._fit_gutter()

    def paint_line_numbers(self, gutter: QWidget, dirty: QRect) -> None:
        """Draw one number per line, aligned right, for the lines in `dirty`."""
        painter = QPainter(gutter)
        painter.setFont(self.font())
        painter.setPen(qt_color(TOKENS.text_muted))
        pad = TOKENS.spacing.sm
        height = self.fontMetrics().height()
        block = self.firstVisibleBlock()
        number = block.blockNumber()
        top = round(
            self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        )
        while block.isValid() and top <= dirty.bottom():
            bottom = top + round(self.blockBoundingRect(block).height())
            if block.isVisible() and bottom >= dirty.top():
                painter.drawText(
                    0,
                    top,
                    gutter.width() - pad,
                    height,
                    Qt.AlignmentFlag.AlignRight,
                    str(number + 1),
                )
            block = block.next()
            top = bottom
            number += 1
        painter.end()

    def visible_lines(self) -> list[tuple[QTextBlock, int, int]]:
        """Each line in view as (block, top, height), in viewport coordinates."""
        lines = []
        block = self.firstVisibleBlock()
        geometry = self.blockBoundingGeometry(block)
        top = round(geometry.translated(self.contentOffset()).top())
        while block.isValid() and top < self.viewport().height():
            height = round(self.blockBoundingRect(block).height())
            if block.isVisible():
                lines.append((block, top, height))
            top += height
            block = block.next()
        return lines

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        self._place_gutter()

    def _gutter_width(self) -> int:
        if not self._numbered:
            return 0
        digits = len(str(max(1, self.blockCount())))
        pad = TOKENS.spacing.sm
        return self.fontMetrics().horizontalAdvance("9") * digits + 2 * pad

    def _fit_gutter(self) -> None:
        self.setViewportMargins(self._gutter_width(), 0, 0, 0)
        self._place_gutter()

    def _place_gutter(self) -> None:
        area = self.contentsRect()
        self._gutter.setGeometry(
            QRect(area.left(), area.top(), self._gutter_width(), area.height())
        )

    def _scroll_gutter(self, rect: QRect, delta: int) -> None:
        if delta:
            self._gutter.scroll(0, delta)
            return
        self._gutter.update(0, rect.y(), self._gutter.width(), rect.height())

    def load(self, text: str) -> None:
        """Replace everything with a fresh, unmodified text. Undo starts over."""
        clean = buffer_text(text)
        self.setPlainText(clean)
        self.document().setModified(False)
        self._tab_text = TAB_CHARACTER if TAB_CHARACTER in clean else " " * TAB_SPACES

    def set_editing(self, editing: bool) -> None:
        """A caret and typing, or a read-only box you can still select from."""
        self.setReadOnly(not editing)
        flags = (
            Qt.TextInteractionFlag.TextEditorInteraction if editing else READING_FLAGS
        )
        self.setTextInteractionFlags(flags)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt naming
        plain_tab = event.key() == Qt.Key.Key_Tab and not (
            event.modifiers() & _TAB_BLOCKERS
        )
        if plain_tab and not self.isReadOnly():
            self.insertPlainText(self._tab_text)
            event.accept()
            return
        super().keyPressEvent(event)
