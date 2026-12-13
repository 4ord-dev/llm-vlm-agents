"""One row of the file tree, and the node that holds a row with its children."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QContextMenuEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QResizeEvent,
)
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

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
from agent_project.gui.file_drag import DragArm, start_tree_drag
from agent_project.gui.file_tree_consts import (
    CTRL_CLICK_MODIFIER,
    EDIT_ERROR_GAP,
    EDIT_ERROR_NAME,
)
from agent_project.gui.file_tree_edit import InlineEdit
from agent_project.gui.icons import icon_pixmap
from agent_project.gui.motion import animate, hover_fade, hover_level
from agent_project.gui.theme import TOKENS, qss_color, qt_color

_QWIDGETSIZE_MAX = 16777215
_HEIGHT_KEY = "tree-height"
_CHEVRON_KEY = "tree-chevron"
_FULL = 1.0


class TreeRow(QWidget):
    """Chevron, icon and elided name. It paints its own hover, selection and ring."""

    clicked = Signal()
    context_requested = Signal(QPoint)
    drag_finished = Signal()

    def __init__(
        self,
        name: str,
        virtual: str,
        is_dir: bool,
        depth: int,
        expandable: bool,
        draggable: bool = False,
    ) -> None:
        super().__init__()
        self.name = name
        self.virtual = virtual
        self.is_dir = is_dir
        self.expandable = is_dir and expandable
        self.depth = depth
        self.selected = False
        self.ring = False
        self.draggable = draggable
        self.drop_target = False
        self.editor: InlineEdit | None = None
        self._open = 0.0
        self._arm = DragArm()
        self._error = QLabel(self)
        self._error.setObjectName(EDIT_ERROR_NAME)
        self._error.setStyleSheet(f"color: {qss_color(TOKENS.danger)};")
        self._error.hide()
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

    def set_drop_target(self, on: bool) -> None:
        """Accent outline while a dragged item may land on this folder."""
        self.drop_target = on
        self.update()

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:  # noqa: N802
        self.context_requested.emit(event.globalPos())
        event.accept()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            event.accept()
            return
        if event.modifiers() & CTRL_CLICK_MODIFIER:
            self.context_requested.emit(event.globalPosition().toPoint())
            event.accept()
            return
        self._arm.press(event.position().toPoint())
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self.draggable and self._arm.travelled(event.position().toPoint()):
            start_tree_drag(self, self.virtual, self.is_dir)
            self._arm.release()
            self.drag_finished.emit()
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._arm.release():
            self.clicked.emit()
        event.accept()

    def begin_edit(self, text: str) -> InlineEdit:
        """Put a name field over the name, with the whole name selected."""
        self.end_edit()
        editor = InlineEdit(text, self)
        editor.setGeometry(self._edit_rect())
        editor.show()
        editor.setFocus(Qt.FocusReason.OtherFocusReason)
        editor.selectAll()
        self.editor = editor
        self.update()
        return editor

    def end_edit(self) -> None:
        if self.editor is not None:
            self.editor.hide()
            self.editor.deleteLater()
            self.editor = None
        self.set_error("")
        self.update()

    def set_error(self, message: str) -> None:
        """An English message under the field; the row grows to hold it."""
        self._error.setText(message)
        self._error.setVisible(bool(message))
        if not message:
            self.setFixedHeight(GUI_FILES_ROW_HEIGHT)
            return
        self._error.adjustSize()
        self.setFixedHeight(
            GUI_FILES_ROW_HEIGHT + self._error.height() + EDIT_ERROR_GAP
        )
        self._place_edit()

    def error_text(self) -> str:
        return self._error.text() if self._error.isVisible() else ""

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._place_edit()

    def _text_left(self) -> float:
        left = GUI_FILES_PAD + self.depth * GUI_FILES_INDENT
        left += GUI_FILES_CHEVRON_PX + GUI_FILES_PAD
        return left + GUI_FILES_ICON_PX + GUI_FILES_PAD

    def _edit_rect(self) -> QRect:
        left = round(self._text_left())
        width = max(self.width() - left - GUI_FILES_PAD, 0)
        return QRect(left, 1, width, GUI_FILES_ROW_HEIGHT - 2)

    def _place_edit(self) -> None:
        if self.editor is None:
            return
        rect = self._edit_rect()
        self.editor.setGeometry(rect)
        self._error.move(rect.left(), GUI_FILES_ROW_HEIGHT)
        self._error.setFixedWidth(rect.width())

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._paint_background(painter)
        left = GUI_FILES_PAD + self.depth * GUI_FILES_INDENT
        middle = GUI_FILES_ROW_HEIGHT / 2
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
        if self.editor is not None:
            painter.end()
            return
        room = max(self.width() - left - GUI_FILES_PAD, 0)
        text = self.fontMetrics().elidedText(
            self.name, Qt.TextElideMode.ElideMiddle, int(room)
        )
        painter.setPen(qt_color(TOKENS.text_primary))
        painter.drawText(
            QRectF(left, 0, room, GUI_FILES_ROW_HEIGHT),
            int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
            text,
        )
        painter.end()

    def _paint_background(self, painter: QPainter) -> None:
        rect = QRectF(0, 0, self.width(), GUI_FILES_ROW_HEIGHT).adjusted(1, 1, -1, -1)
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
        if self.ring or self.drop_target:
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
