"""One row of the file tree, and the node that holds a row with its children."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QVBoxLayout, QWidget

from agent_project.consts import (
    GUI_FILES_CHEVRON_PX,
    GUI_FILES_COLLAPSED_ANGLE,
    GUI_FILES_ICON_PX,
    GUI_FILES_INDENT,
    GUI_FILES_PAD,
    GUI_FILES_RING_WIDTH,
    GUI_FILES_ROW_HEIGHT,
    GUI_FILES_ROW_RADIUS,
)
from agent_project.gui.file_drag import DragArm, start_file_drag
from agent_project.gui.icons import icon_pixmap
from agent_project.gui.motion import animate, hover_fade, hover_level
from agent_project.gui.theme import TOKENS, qt_color

_QWIDGETSIZE_MAX = 16777215
_HEIGHT_KEY = "tree-height"
_CHEVRON_KEY = "tree-chevron"
_FULL = 1.0


class TreeRow(QWidget):
    """Chevron, icon and elided name. It paints its own hover, selection and ring."""

    clicked = Signal()

    def __init__(
        self, name: str, virtual: str, is_dir: bool, depth: int, expandable: bool
    ) -> None:
        super().__init__()
        self.name = name
        self.virtual = virtual
        self.is_dir = is_dir
        self.expandable = is_dir and expandable
        self.depth = depth
        self.selected = False
        self.ring = False
        self._open = 0.0
        self._arm = DragArm()
        self.setFixedHeight(GUI_FILES_ROW_HEIGHT)
        self.setToolTip(virtual)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        hover_fade(self)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt naming
        return QSize(0, GUI_FILES_ROW_HEIGHT)

    def open_progress(self) -> float:
        return self._open

    def set_open_progress(self, value: float) -> None:
        self._open = value
        self.update()

    def set_selected(self, selected: bool, ring: bool) -> None:
        self.selected = selected
        self.ring = ring and selected
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            event.accept()
            return
        if self.is_dir:
            self.clicked.emit()
        else:
            self._arm.press(event.position().toPoint())
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if not self.is_dir and self._arm.travelled(event.position().toPoint()):
            start_file_drag(self, self.virtual)
            self._arm.release()
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if not self.is_dir and self._arm.release():
            self.clicked.emit()
        event.accept()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._paint_background(painter)
        left = GUI_FILES_PAD + self.depth * GUI_FILES_INDENT
        middle = self.height() / 2
        if self.expandable:
            self._paint_chevron(painter, left + GUI_FILES_CHEVRON_PX / 2, middle)
        left += GUI_FILES_CHEVRON_PX + GUI_FILES_PAD
        icon = icon_pixmap(
            "workspace" if self.is_dir else "file",
            TOKENS.text_secondary,
            GUI_FILES_ICON_PX,
        )
        painter.drawPixmap(round(left), round(middle - GUI_FILES_ICON_PX / 2), icon)
        left += GUI_FILES_ICON_PX + GUI_FILES_PAD
        room = max(self.width() - left - GUI_FILES_PAD, 0)
        text = self.fontMetrics().elidedText(
            self.name, Qt.TextElideMode.ElideMiddle, int(room)
        )
        painter.setPen(qt_color(TOKENS.text_primary))
        painter.drawText(
            QRectF(left, 0, room, self.height()),
            int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
            text,
        )
        painter.end()

    def _paint_background(self, painter: QPainter) -> None:
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        level = hover_level(self)
        if level > 0 and not self.selected:
            fill = QColor(qt_color(TOKENS.hover_fill))
            fill.setAlpha(round(fill.alpha() * level))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(rect, GUI_FILES_ROW_RADIUS, GUI_FILES_ROW_RADIUS)
        if self.selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(qt_color(TOKENS.selection))
            painter.drawRoundedRect(rect, GUI_FILES_ROW_RADIUS, GUI_FILES_ROW_RADIUS)
        if self.ring:
            painter.setPen(QPen(qt_color(TOKENS.accent), GUI_FILES_RING_WIDTH))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect, GUI_FILES_ROW_RADIUS, GUI_FILES_ROW_RADIUS)

    def _paint_chevron(self, painter: QPainter, x: float, y: float) -> None:
        pixmap = icon_pixmap(
            "chevron-down", TOKENS.text_secondary, GUI_FILES_CHEVRON_PX
        )
        painter.save()
        painter.translate(x, y)
        painter.rotate(GUI_FILES_COLLAPSED_ANGLE * (_FULL - self._open))
        painter.drawPixmap(
            -GUI_FILES_CHEVRON_PX // 2, -GUI_FILES_CHEVRON_PX // 2, pixmap
        )
        painter.restore()


class TreeNode(QWidget):
    """A row plus a body that holds its children and animates open and shut."""

    def __init__(self, row: TreeRow, parent_node: TreeNode | None) -> None:
        super().__init__()
        self.row = row
        self.parent_node = parent_node
        self.child_nodes: list[TreeNode] = []
        self.loaded = False
        self.expanded = False
        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(0)
        self.body.setMaximumHeight(0)
        self.body.hide()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(row)
        layout.addWidget(self.body)

    def set_open(self, opened: bool, animated: bool = True) -> None:
        """Open or close the body; reduced motion snaps both height and chevron."""
        self.expanded = opened
        target = _FULL if opened else 0.0
        if not animated:
            self._finish(opened)
            self.row.set_open_progress(target)
            return
        duration = TOKENS.motion.base
        animate(
            self.row,
            self.row.open_progress(),
            target,
            self.row.set_open_progress,
            duration,
            key=_CHEVRON_KEY,
        )
        if opened:
            self.body.show()
            self.body.layout().activate()
            full = self.body.sizeHint().height()
            start, end = float(self.body.height()), float(full)
        else:
            start, end = float(self.body.height()), 0.0
        animate(
            self.body,
            start,
            end,
            lambda value: self.body.setMaximumHeight(round(value)),
            duration,
            on_done=lambda: self._finish(opened),
            key=_HEIGHT_KEY,
        )

    def _finish(self, opened: bool) -> None:
        if opened:
            self.body.show()
            self.body.setMaximumHeight(_QWIDGETSIZE_MAX)
            return
        self.body.setMaximumHeight(0)
        self.body.hide()
