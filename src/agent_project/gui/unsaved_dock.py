"""The right dock: one column of files with unsaved edits, icon over name."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QVBoxLayout, QWidget

from agent_project.consts import (
    GUI_UNSAVED_DOT_INSET,
    GUI_UNSAVED_DOT_PX,
    GUI_UNSAVED_ICON_PX,
    GUI_UNSAVED_ICON_TOP,
    GUI_UNSAVED_ITEM_GAP,
    GUI_UNSAVED_ITEM_HEIGHT,
    GUI_UNSAVED_ITEM_RADIUS,
    GUI_UNSAVED_NAME_PAD,
)
from agent_project.gui.icons import icon_pixmap
from agent_project.gui.motion import hover_fade, hover_level
from agent_project.gui.panels import GlassPanel
from agent_project.gui.theme import TOKENS, qt_color


class UnsavedItem(QWidget):
    """A file icon with its elided name underneath. Hover shows the virtual path."""

    clicked = Signal(str)

    def __init__(self, virtual: str) -> None:
        super().__init__()
        self.virtual = virtual
        self.name = virtual.rsplit("/", 1)[-1]
        self.setFixedHeight(GUI_UNSAVED_ITEM_HEIGHT)
        self.setToolTip(virtual)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        hover_fade(self)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt naming
        return QSize(0, GUI_UNSAVED_ITEM_HEIGHT)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            self.clicked.emit(self.virtual)
        event.accept()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        level = hover_level(self)
        if level > 0:
            fill = QColor(qt_color(TOKENS.hover_fill))
            fill.setAlpha(round(fill.alpha() * level))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(
                QRectF(self.rect()), GUI_UNSAVED_ITEM_RADIUS, GUI_UNSAVED_ITEM_RADIUS
            )
        icon = icon_pixmap("file", TOKENS.text_secondary, GUI_UNSAVED_ICON_PX)
        painter.drawPixmap(
            round((self.width() - GUI_UNSAVED_ICON_PX) / 2), GUI_UNSAVED_ICON_TOP, icon
        )
        painter.setBrush(qt_color(TOKENS.accent))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(
            QRectF(
                self.width() - GUI_UNSAVED_DOT_INSET - GUI_UNSAVED_DOT_PX,
                GUI_UNSAVED_ICON_TOP,
                GUI_UNSAVED_DOT_PX,
                GUI_UNSAVED_DOT_PX,
            )
        )
        top = GUI_UNSAVED_ICON_TOP + GUI_UNSAVED_ICON_PX + GUI_UNSAVED_NAME_PAD
        room = self.width() - 2 * GUI_UNSAVED_NAME_PAD
        text = self.fontMetrics().elidedText(
            self.name, Qt.TextElideMode.ElideMiddle, room
        )
        painter.setPen(qt_color(TOKENS.text_primary))
        painter.drawText(
            QRectF(GUI_UNSAVED_NAME_PAD, top, room, self.height() - top),
            int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop),
            text,
        )
        painter.end()


class UnsavedDock(GlassPanel):
    """Same glass and radius as the left panel, in a column of its own."""

    file_requested = Signal(str)

    def __init__(self) -> None:
        super().__init__(TOKENS.radii.panel)
        self.setFixedWidth(TOKENS.layout.unsaved_dock_width)
        margin = TOKENS.spacing.sm
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(margin, margin, margin, margin)
        self._column.setSpacing(GUI_UNSAVED_ITEM_GAP)
        self._column.addStretch(1)
        self._items: list[UnsavedItem] = []

    def items(self) -> list[UnsavedItem]:
        return list(self._items)

    def set_files(self, virtuals: list[str]) -> None:
        """Show these files, in this order. An unchanged list is left alone."""
        if virtuals == [item.virtual for item in self._items]:
            return
        for item in self._items:
            self._column.removeWidget(item)
            item.hide()
            item.deleteLater()
        self._items = []
        for virtual in virtuals:
            item = UnsavedItem(virtual)
            item.clicked.connect(self.file_requested)
            self._column.insertWidget(len(self._items), item)
            self._items.append(item)
