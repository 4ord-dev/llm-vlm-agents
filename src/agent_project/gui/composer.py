"""Multi-line composer: Enter sends, Shift+Enter adds a line, images paste in."""

from __future__ import annotations

import math

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import (
    QColor,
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
)
from PySide6.QtWidgets import QFrame, QPlainTextEdit

from agent_project.gui.theme import TOKENS, qt_color

_ENTER_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter)


class Composer(QPlainTextEdit):
    submitted = Signal()
    image_pasted = Signal(QImage)

    def __init__(self) -> None:
        super().__init__()
        self.setTabChangesFocus(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.document().setDocumentMargin(0)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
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

    def canInsertFromMimeData(self, source) -> bool:  # noqa: N802
        return source.hasImage() or super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source) -> None:  # noqa: N802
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

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        bar = self.verticalScrollBar()
        if bar.maximum() <= 0:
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
        self._fade_edges(
            layer, bar.value() > bar.minimum(), bar.value() < bar.maximum()
        )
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
