"""Multi-line composer: Enter sends, Shift+Enter adds a line, images paste in."""

from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
    QImage,
    QKeyEvent,
    QLinearGradient,
    QPainter,
    QPaintEvent,
    QPixmap,
    QResizeEvent,
    QTextBlock,
    QTextCursor,
    QTextLayout,
    QTextOption,
)
from PySide6.QtWidgets import QFrame, QPlainTextEdit

from agent_project.gui.file_drag import dragged_file
from agent_project.gui.theme import TOKENS, qt_color

_ENTER_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter)


def local_files(source) -> list[Path]:
    """Local file paths on the pasteboard. Finder also adds the file's icon."""
    if not source.hasUrls():
        return []
    return [Path(url.toLocalFile()) for url in source.urls() if url.isLocalFile()]


class Composer(QPlainTextEdit):
    submitted = Signal()
    image_pasted = Signal(QImage)
    files_pasted = Signal(list)
    file_dragged = Signal(bool)
    file_dropped = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setTabChangesFocus(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.document().setDocumentMargin(0)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        font = self.font()
        font.setPixelSize(TOKENS.fonts.composer)
        self.setFont(font)
        self._max_height = TOKENS.layout.composer_button
        self.document().documentLayout().documentSizeChanged.connect(self._fit_height)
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

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if not dragged_file(event.mimeData()):
            super().dragEnterEvent(event)
            return
        self.file_dragged.emit(True)
        event.acceptProposedAction()

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:  # noqa: N802
        if not dragged_file(event.mimeData()):
            super().dragMoveEvent(event)
            return
        event.acceptProposedAction()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:  # noqa: N802
        self.file_dragged.emit(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        virtual = dragged_file(event.mimeData())
        if not virtual:
            super().dropEvent(event)
            return
        self.file_dragged.emit(False)
        self.file_dropped.emit(virtual)
        event.acceptProposedAction()

    def canInsertFromMimeData(self, source) -> bool:  # noqa: N802
        return (
            bool(local_files(source))
            or source.hasImage()
            or super().canInsertFromMimeData(source)
        )

    def insertFromMimeData(self, source) -> None:  # noqa: N802
        files = local_files(source)
        if files:
            self.files_pasted.emit(files)
            return
        if source.hasImage():
            image = source.imageData()
            if isinstance(image, QImage) and not image.isNull():
                self.image_pasted.emit(image)
            return
        super().insertFromMimeData(source)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit_height()

    def scrollContentsBy(self, dx: int, dy: int) -> None:  # noqa: N802
        super().scrollContentsBy(dx, dy)
        self.viewport().update()

    def fade_edges_active(self) -> tuple[bool, bool]:
        """(top, bottom) fades, decided in pixels, never over the caret's line.

        Qt keeps one line of scroll slack, so the scroll range cannot tell an
        overflowing text from a short one.
        """
        spacing = self.fontMetrics().lineSpacing()
        lines = max(
            math.ceil(self.document().documentLayout().documentSize().height()), 1
        )
        view = self.viewport().height()
        if lines * spacing <= view + 1:
            return False, False
        first = self.verticalScrollBar().value()
        top = first > 0
        bottom = (lines - first) * spacing > view + 1
        caret = self.cursorRect()
        zone = TOKENS.layout.composer_fade
        top = top and caret.top() >= zone
        bottom = bottom and caret.bottom() <= view - zone
        return top, bottom

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        top, bottom = self.fade_edges_active()
        if not top and not bottom:
            super().paintEvent(event)
            return
        # Long text: draw the blocks into a transparent layer, fade its top and
        # bottom edges, then blit. Erasing the live viewport would punch holes.
        ratio = self.devicePixelRatio()
        layer = QPixmap(self.viewport().size() * ratio)
        layer.setDevicePixelRatio(ratio)
        layer.fill(Qt.GlobalColor.transparent)
        painter = QPainter(layer)
        self._paint_blocks(painter)
        painter.end()
        self._fade_edges(layer, top, bottom)
        painter = QPainter(self.viewport())
        painter.drawPixmap(0, 0, layer)
        painter.end()

    def _paint_blocks(self, painter: QPainter) -> None:
        """Text, selection and caret for the visible blocks, like QPlainTextEdit."""
        painter.setPen(qt_color(TOKENS.text_primary))
        origin = self.contentOffset()
        cursor = self.textCursor()
        visible = self.viewport().height()
        block = self.firstVisibleBlock()
        while block.isValid() and origin.y() <= visible:
            layout = block.layout()
            layout.draw(painter, origin, self._selection_ranges(block, cursor))
            if self.hasFocus() and cursor.block() == block:
                layout.drawCursor(painter, origin, cursor.position() - block.position())
            origin.setY(origin.y() + self.blockBoundingRect(block).height())
            block = block.next()

    def _selection_ranges(
        self, block: QTextBlock, cursor: QTextCursor
    ) -> list[QTextLayout.FormatRange]:
        start = max(cursor.selectionStart() - block.position(), 0)
        end = min(cursor.selectionEnd() - block.position(), block.length())
        if not cursor.hasSelection() or end <= start:
            return []
        span = QTextLayout.FormatRange()
        span.start, span.length = start, end - start
        span.format.setBackground(qt_color(TOKENS.selection))
        return [span]

    def _fade_edges(self, layer: QPixmap, top: bool, bottom: bool) -> None:
        height = self.viewport().height()
        stop = min(TOKENS.layout.composer_fade / height, 0.5)
        gradient = QLinearGradient(0, 0, 0, height)
        gradient.setColorAt(0.0, QColor(0, 0, 0, 0 if top else 255))
        gradient.setColorAt(stop, QColor(0, 0, 0, 255))
        gradient.setColorAt(1.0 - stop, QColor(0, 0, 0, 255))
        gradient.setColorAt(1.0, QColor(0, 0, 0, 0 if bottom else 255))
        painter = QPainter(layer)
        mode = QPainter.CompositionMode.CompositionMode_DestinationIn
        painter.setCompositionMode(mode)
        painter.fillRect(self.viewport().rect(), gradient)
        painter.end()

    def set_max_height(self, height: int) -> None:
        """Cap the box (px); long text scrolls inside it with faded edges."""
        self._max_height = max(height, TOKENS.layout.composer_button)
        self._fit_height()

    def _fit_height(self) -> None:
        """Track the content: grow up to the cap, shrink back as text goes.

        One line sits exactly centred on the button row: the viewport margins
        carry the offset, so the caret and the placeholder share it.
        """
        spacing = self.fontMetrics().lineSpacing()
        inset = max((TOKENS.layout.composer_button - spacing) // 2, 0)
        self.setViewportMargins(0, inset, 0, inset)
        # A plain-text layout reports its height in lines, wrapped ones included.
        lines = max(
            math.ceil(self.document().documentLayout().documentSize().height()), 1
        )
        wanted = lines * spacing + 2 * inset
        height = min(max(wanted, TOKENS.layout.composer_button), self._max_height)
        if height != self.height() or height != self.minimumHeight():
            self.setFixedHeight(height)
