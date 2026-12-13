"""Dragging a virtual file: the payload, the small preview and the drag threshold.

Only the virtual path travels. A host path is never put on the pasteboard.
"""

from __future__ import annotations

from PySide6.QtCore import QMimeData, QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QDrag, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from agent_project.consts import (
    GUI_DRAG_PREVIEW_ALPHA,
    GUI_DRAG_PREVIEW_GAP,
    GUI_DRAG_PREVIEW_PAD,
    GUI_DRAG_PREVIEW_RADIUS,
    GUI_FILE_MIME,
    GUI_FILES_ICON_PX,
)
from agent_project.gui.file_tree_consts import GUI_TREE_MIME
from agent_project.gui.icons import icon_pixmap
from agent_project.gui.theme import TOKENS, qt_color


def file_mime(virtual: str) -> QMimeData:
    mime = QMimeData()
    mime.setData(GUI_FILE_MIME, virtual.encode("utf-8"))
    return mime


def dragged_file(mime: QMimeData) -> str:
    """The virtual path being dragged, or an empty string for any other drag."""
    if not mime.hasFormat(GUI_FILE_MIME):
        return ""
    return bytes(mime.data(GUI_FILE_MIME)).decode("utf-8")


def tree_mime(virtual: str, is_dir: bool) -> QMimeData:
    """A tree item. A file also carries the chat mime; a folder never does."""
    mime = file_mime(virtual) if not is_dir else QMimeData()
    mime.setData(GUI_TREE_MIME, virtual.encode("utf-8"))
    return mime


def dragged_tree_item(mime: QMimeData) -> str:
    """The virtual path of a tree item being dragged, or an empty string."""
    if not mime.hasFormat(GUI_TREE_MIME):
        return ""
    return bytes(mime.data(GUI_TREE_MIME)).decode("utf-8")


def drag_preview(virtual: str, is_dir: bool = False) -> QPixmap:
    """A small pill: the item icon and its name."""
    name = virtual.rsplit("/", 1)[-1]
    font = QApplication.font()
    width = QApplication.fontMetrics().horizontalAdvance(name)
    pad = GUI_DRAG_PREVIEW_PAD
    size = (
        2 * pad + GUI_FILES_ICON_PX + GUI_DRAG_PREVIEW_GAP + width,
        2 * pad + max(GUI_FILES_ICON_PX, QApplication.fontMetrics().height()),
    )
    ratio = QApplication.primaryScreen().devicePixelRatio()
    pixmap = QPixmap(round(size[0] * ratio), round(size[1] * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    fill = QColor(qt_color(TOKENS.glass_fill_solid))
    fill.setAlpha(GUI_DRAG_PREVIEW_ALPHA)
    painter.setBrush(fill)
    painter.setPen(qt_color(TOKENS.glass_stroke))
    painter.drawRoundedRect(
        QRectF(0, 0, size[0], size[1]),
        GUI_DRAG_PREVIEW_RADIUS,
        GUI_DRAG_PREVIEW_RADIUS,
    )
    painter.drawPixmap(
        pad,
        round((size[1] - GUI_FILES_ICON_PX) / 2),
        icon_pixmap(
            "workspace" if is_dir else "file", TOKENS.text_secondary, GUI_FILES_ICON_PX
        ),
    )
    painter.setFont(font)
    painter.setPen(qt_color(TOKENS.text_primary))
    painter.drawText(
        QRectF(pad + GUI_FILES_ICON_PX + GUI_DRAG_PREVIEW_GAP, 0, width + pad, size[1]),
        int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
        name,
    )
    painter.end()
    return pixmap


def start_file_drag(source: QWidget, virtual: str) -> None:
    """Run a copy drag of one file. Returns when the drop is over."""
    drag = QDrag(source)
    drag.setMimeData(file_mime(virtual))
    drag.setPixmap(drag_preview(virtual))
    drag.exec(Qt.DropAction.CopyAction)


def start_tree_drag(source: QWidget, virtual: str, is_dir: bool) -> None:
    """Run a drag of one tree item. A move unless Option/Alt asks for a copy."""
    drag = QDrag(source)
    drag.setMimeData(tree_mime(virtual, is_dir))
    drag.setPixmap(drag_preview(virtual, is_dir))
    drag.exec(
        Qt.DropAction.MoveAction | Qt.DropAction.CopyAction,
        Qt.DropAction.MoveAction,
    )


class DragArm:
    """Tells a click from a drag: a press arms it, travel past the threshold fires."""

    def __init__(self) -> None:
        self._origin: QPoint | None = None
        self.dragged = False

    def press(self, point: QPoint) -> None:
        self._origin = point
        self.dragged = False

    def release(self) -> bool:
        """True when this press was a plain click (it never became a drag)."""
        was_click = self._origin is not None and not self.dragged
        self._origin = None
        self.dragged = False
        return was_click

    def travelled(self, point: QPoint) -> bool:
        """True once, when the pointer first moves past the drag threshold."""
        if self._origin is None or self.dragged:
            return False
        distance = (point - self._origin).manhattanLength()
        if distance < QApplication.startDragDistance():
            return False
        self.dragged = True
        return True
