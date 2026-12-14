"""Dragging tree items onto folders: the rules, the highlight and the hover expand."""

from __future__ import annotations

from typing import TYPE_CHECKING

import shiboken6
from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QDragMoveEvent, QDropEvent

from agent_project.files.tree import Root, parent_virtual
from agent_project.gui.file_drag import dragged_tree_item
from agent_project.gui.file_tree_consts import EXPAND_HOVER_MS
from agent_project.gui.file_tree_menu import in_trash, root_of
from agent_project.gui.file_tree_rows import TreeRow
from agent_project.gui.file_tree_transfer import TreeTransfer

if TYPE_CHECKING:
    from agent_project.gui.file_tree_panel import FileTreePanel

_HOVER_EVENTS = (QEvent.Type.DragEnter, QEvent.Type.DragMove)


def wants_copy(event: QDragMoveEvent | QDropEvent) -> bool:
    """True while Option (Alt) is held; a plain drag is a move."""
    return bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)


class TreeDrop(QObject):
    """Watches the rows. Only tree items are taken; chat drops are left alone."""

    def __init__(self, panel: FileTreePanel, transfer: TreeTransfer) -> None:
        super().__init__(panel)
        self._panel = panel
        self._transfer = transfer
        self._roots: list[Root] | None = None
        self._over: TreeRow | None = None
        self._pending: tuple[str, str, bool] | None = None
        self.expand_timer = QTimer(self)
        self.expand_timer.setSingleShot(True)
        self.expand_timer.setInterval(EXPAND_HOVER_MS)
        self.expand_timer.timeout.connect(self._expand_hovered)

    def watch(self, row: TreeRow) -> None:
        """Make a row a drop target and listen to its drag events."""
        row.setAcceptDrops(True)
        row.installEventFilter(self)
        row.drag_finished.connect(self.schedule)

    def can_drop(self, source: str, target: TreeRow) -> bool:
        """The drop rules: a folder or root, never itself, a child, or its parent.

        Trash items are not dropped onto Trash again.
        """
        if not target.is_dir:
            return False
        folder = target.virtual
        if folder == source or folder.startswith(f"{source}/"):
            return False
        if parent_virtual(source) == folder:
            return False
        if in_trash(source) and in_trash(folder):
            return False
        moved = self._panel.node(source)
        if moved is None or moved.parent_node is None:
            return False
        if self._roots is None:
            self._roots = self._panel.tree().list_roots()
        root = root_of(self._roots, folder)
        return root is not None and root.online and not root.read_only

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if not isinstance(watched, TreeRow):
            return False
        kind = event.type()
        if kind in _HOVER_EVENTS and isinstance(event, QDragMoveEvent):
            return self._hover(watched, event)
        if kind == QEvent.Type.DragLeave:
            self._clear()
            return False
        if kind == QEvent.Type.Drop and isinstance(event, QDropEvent):
            return self._dropped(watched, event)
        return False

    def _hover(self, row: TreeRow, event: QDragMoveEvent) -> bool:
        source = dragged_tree_item(event.mimeData())
        if not source:
            return False
        if not self.can_drop(source, row):
            self._clear()
            event.ignore()
            return True
        self._highlight(row)
        event.setDropAction(self._action(event))
        event.accept()
        return True

    def _dropped(self, row: TreeRow, event: QDropEvent) -> bool:
        source = dragged_tree_item(event.mimeData())
        if not source:
            return False
        self._clear()
        if not self.can_drop(source, row):
            event.ignore()
            return True
        copy = wants_copy(event)
        event.setDropAction(self._action(event))
        event.accept()
        self._pending = (source, row.virtual, copy)
        return True

    def _action(self, event: QDragMoveEvent | QDropEvent) -> Qt.DropAction:
        if wants_copy(event):
            return Qt.DropAction.CopyAction
        return Qt.DropAction.MoveAction

    def _highlight(self, row: TreeRow) -> None:
        if self._over is row:
            return
        self._clear(keep_roots=True)
        self._over = row
        row.set_drop_target(True)
        node = self._panel.node(row.virtual)
        if node is not None and not node.expanded:
            self.expand_timer.start()

    def _clear(self, *, keep_roots: bool = False) -> None:
        self.expand_timer.stop()
        if self._over is not None:
            if shiboken6.isValid(self._over):
                self._over.set_drop_target(False)
            self._over = None
        if not keep_roots:
            self._roots = None

    def _expand_hovered(self) -> None:
        if self._over is None:
            return
        node = self._panel.node(self._over.virtual)
        if node is not None:
            self._panel.expand(node)

    def schedule(self) -> None:
        """The drag is over: run the drop it left, outside the drag's own loop."""
        self._clear()
        if self._pending is not None:
            QTimer.singleShot(0, self, self.run_pending)

    def run_pending(self) -> None:
        pending, self._pending = self._pending, None
        if pending is None:
            return
        source, target, copy = pending
        self._transfer.run(source, target, copy=copy)
