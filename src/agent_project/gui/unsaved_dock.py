"""The right dock: one column of files with unsaved edits, icon over name."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
)
from PySide6.QtWidgets import QVBoxLayout, QWidget

from agent_project.consts import (
    GUI_UNSAVED_DOT_INSET,
    GUI_UNSAVED_DOT_PX,
    GUI_UNSAVED_DROP_LINE_WIDTH,
    GUI_UNSAVED_ICON_PX,
    GUI_UNSAVED_ICON_TOP,
    GUI_UNSAVED_ITEM_GAP,
    GUI_UNSAVED_ITEM_HEIGHT,
    GUI_UNSAVED_ITEM_RADIUS,
    GUI_UNSAVED_NAME_PAD,
)
from agent_project.gui.file_drag import DragArm, dragged_file, start_file_drag
from agent_project.gui.icons import icon_pixmap
from agent_project.gui.motion import hover_fade, hover_level
from agent_project.gui.panels import GlassPanel
from agent_project.gui.theme import TOKENS, qt_color

DOCK_DELETED = "deleted"


class UnsavedItem(QWidget):
    """A file icon with its elided name underneath. Hover shows the virtual path."""

    clicked = Signal(str)

    def __init__(self, virtual: str, *, deleted: bool = False) -> None:
        super().__init__()
        self.virtual = virtual
        self.deleted = deleted
        self.name = virtual.rsplit("/", 1)[-1]
        self.setFixedHeight(GUI_UNSAVED_ITEM_HEIGHT)
        self.setToolTip(f"{virtual}\n{DOCK_DELETED}" if deleted else virtual)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._arm = DragArm()
        hover_fade(self)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt naming
        return QSize(0, GUI_UNSAVED_ITEM_HEIGHT)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._arm.press(event.position().toPoint())
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._arm.travelled(event.position().toPoint()):
            start_file_drag(self, self.virtual)
            self._arm.release()
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        inside = self.rect().contains(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and self._arm.release():
            if inside:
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
    reordered = Signal(list)

    def __init__(self) -> None:
        super().__init__(TOKENS.radii.panel)
        self.setAcceptDrops(True)
        self._drop_index: int | None = None
        self.setFixedWidth(TOKENS.layout.unsaved_dock_width)
        margin = TOKENS.spacing.sm
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(margin, margin, margin, margin)
        self._column.setSpacing(GUI_UNSAVED_ITEM_GAP)
        self._column.addStretch(1)
        self._items: list[UnsavedItem] = []

    def items(self) -> list[UnsavedItem]:
        return list(self._items)

    def set_files(self, virtuals: list[str], deleted: set[str] | None = None) -> None:
        """Show these files, in this order. An unchanged list is left alone."""
        gone = deleted or set()
        marks = [(path, path in gone) for path in virtuals]
        current = [(item.virtual, item.deleted) for item in self._items]
        if marks == current:
            return
        for item in self._items:
            self._column.removeWidget(item)
            item.hide()
            item.deleteLater()
        self._items = []
        for virtual in virtuals:
            item = UnsavedItem(virtual, deleted=virtual in gone)
            item.clicked.connect(self.file_requested)
            self._column.insertWidget(len(self._items), item)
            self._items.append(item)

    # ---- reordering by drag -----------------------------------------------

    def drop_index_at(self, y: float) -> int:
        """Where a dragged item would land: the count of items above `y`."""
        return sum(1 for item in self._items if y > item.geometry().center().y())

    def drop_index(self) -> int | None:
        return self._drop_index

    def _own_file(self, event: QDragEnterEvent | QDragMoveEvent | QDropEvent) -> str:
        virtual = dragged_file(event.mimeData())
        if virtual in [item.virtual for item in self._items]:
            return virtual
        return ""

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if self._own_file(event):
            event.acceptProposedAction()
            return
        event.ignore()

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:  # noqa: N802
        if not self._own_file(event):
            event.ignore()
            return
        self._drop_index = self.drop_index_at(event.position().y())
        self.update()
        event.acceptProposedAction()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:  # noqa: N802
        self._drop_index = None
        self.update()
        event.accept()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        virtual = self._own_file(event)
        index = self.drop_index_at(event.position().y())
        self._drop_index = None
        self.update()
        if not virtual:
            event.ignore()
            return
        current = [item.virtual for item in self._items]
        order = [path for path in current if path != virtual]
        above = sum(1 for item in self._items[:index] if item.virtual != virtual)
        order.insert(above, virtual)
        event.acceptProposedAction()
        if order != current:
            self.reordered.emit(order)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        super().paintEvent(event)
        index = self._drop_index
        if index is None or not self._items:
            return
        if index < len(self._items):
            y = self._items[index].geometry().top() - GUI_UNSAVED_ITEM_GAP // 2
        else:
            y = self._items[-1].geometry().bottom() + GUI_UNSAVED_ITEM_GAP // 2
        painter = QPainter(self)
        pen = painter.pen()
        pen.setColor(qt_color(TOKENS.accent))
        pen.setWidth(GUI_UNSAVED_DROP_LINE_WIDTH)
        painter.setPen(pen)
        margin = TOKENS.spacing.sm
        painter.drawLine(margin, y, self.width() - margin, y)
        painter.end()
