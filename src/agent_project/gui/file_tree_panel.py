"""The Files page: roots as groups, folders that open on demand, keyboard first."""

from __future__ import annotations

import time
import weakref
from collections.abc import Callable

import shiboken6
from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import (
    QContextMenuEvent,
    QFocusEvent,
    QKeyEvent,
    QKeySequence,
    QResizeEvent,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from agent_project.consts import (
    GUI_FILES_CHEVRON_PX,
    GUI_FILES_DELETE_KEYS,
    GUI_FILES_EMPTY,
    GUI_FILES_INDENT,
    GUI_FILES_PAD,
    GUI_FILES_REFRESH_KEYS,
    GUI_FILES_TRASH_KEYS,
    GUI_FILES_TYPE_RESET_S,
)
from agent_project.files.tree import (
    FileTree,
    Root,
    folder_changes,
    moved_path,
    parent_virtual,
)
from agent_project.gui.file_tree_actions import TreeActions, TreeServices
from agent_project.gui.file_tree_drop import TreeDrop
from agent_project.gui.file_tree_header import FilesHeader
from agent_project.gui.file_tree_redraw import FolderRedraw
from agent_project.gui.file_tree_rows import TreeNode, TreeRow
from agent_project.gui.file_tree_transfer import TreeTransfer
from agent_project.gui.theme import TOKENS
from agent_project.mounts import StorePathError, normalize_virtual_path

_TOGGLE_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space)
_FOCUS_TAB_REASONS = (
    Qt.FocusReason.TabFocusReason,
    Qt.FocusReason.BacktabFocusReason,
)


def _relay(panel_ref: weakref.ref) -> Callable[[str], None]:
    """A `folder_changed` listener that may run on an agent thread.

    The signal carries the folder to the GUI thread. A closed panel is skipped.
    """

    def listener(folder: str) -> None:
        panel = panel_ref()
        if panel is None or not shiboken6.isValid(panel):
            return
        try:
            panel._folder_changed.emit(folder)
        except RuntimeError:
            return

    return listener


class FileTreePanel(FolderRedraw, QScrollArea):
    """Virtual roots and their folders. It only reads; a file click is a signal."""

    state_changed = Signal()
    file_activated = Signal(str)
    _folder_changed = Signal(str)

    def __init__(self, tree_source: Callable[[], FileTree]) -> None:
        super().__init__()
        self._tree_source = tree_source
        self._tree: FileTree | None = None
        self._nodes: dict[str, TreeNode] = {}
        self._roots: list[TreeNode] = []
        self._selected: TreeNode | None = None
        self._follow_path = ""
        self._typed = ""
        self._typed_at = 0.0
        self._quiet = False
        self._show_hidden = False
        self._root_keys: list[tuple[str, bool]] = []
        self._actions: TreeActions | None = None
        self._drop_zone: TreeDrop | None = None
        self.setObjectName("file-tree")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        holder = QWidget()
        self._column = QVBoxLayout(holder)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(0)
        self._column.addStretch(1)
        self.setWidget(holder)
        self.header = FilesHeader()
        self.header.setParent(self)
        self.setViewportMargins(0, self.header.height(), 0, 0)
        self.header.refresh_button.clicked.connect(self.refresh)
        self.header.hidden_button.toggled.connect(self._hidden_toggled)
        self._refresh_keys = QShortcut(QKeySequence(GUI_FILES_REFRESH_KEYS), self)
        self._refresh_keys.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._refresh_keys.activated.connect(self.refresh)
        self._remove_keys = [
            self._remove_shortcut(GUI_FILES_TRASH_KEYS, self._trash_selected),
            *(
                self._remove_shortcut(keys, self._delete_selected)
                for keys in GUI_FILES_DELETE_KEYS
            ),
        ]
        self._folder_changed.connect(self._on_folder_changed)
        folder_changes().subscribe(_relay(weakref.ref(self)))

    def _remove_shortcut(self, keys: str, handler: Callable[[], None]) -> QShortcut:
        """Only while the tree itself has focus, so a row editor keeps its own keys."""
        shortcut = QShortcut(QKeySequence(keys), self)
        shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        shortcut.activated.connect(handler)
        return shortcut

    def _trash_selected(self) -> None:
        if self._actions is not None and self._selected is not None:
            self._actions.trash(self._selected)

    def _delete_selected(self) -> None:
        if self._actions is not None and self._selected is not None:
            self._actions.delete(self._selected)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.header.setGeometry(0, 0, self.viewport().width(), self.header.height())

    # ---- actions ---------------------------------------------------------

    def attach(self, services: TreeServices) -> TreeActions:
        """Let the window lend the store, hub and trust that the menu writes with."""
        self._actions = TreeActions(self, services)
        transfer = TreeTransfer(self, services, self._actions.runner)
        self._drop_zone = TreeDrop(self, transfer)
        for node in self._nodes.values():
            self._drop_zone.watch(node.row)
        return self._actions

    def drop(self) -> TreeDrop | None:
        return self._drop_zone

    def actions(self) -> TreeActions | None:
        return self._actions

    def tree(self) -> FileTree:
        """The tree the rows come from; the roots are read the first time."""
        if self._tree is None:
            self.reload()
        assert self._tree is not None
        return self._tree

    def popup_menu(self, node: TreeNode, global_pos: QPoint) -> None:
        """Select the row and show its context menu."""
        if self._actions is None:
            return
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self.select(node)
        menu = self._actions.menu_for(node)
        menu.exec(global_pos)
        menu.deleteLater()

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:  # noqa: N802
        """Empty space inside a folder or root group acts on that group."""
        node = self._group_at(event.globalPos())
        if node is None:
            super().contextMenuEvent(event)
            return
        self.popup_menu(node, event.globalPos())
        event.accept()

    def _group_at(self, global_pos: QPoint) -> TreeNode | None:
        widget = QApplication.widgetAt(global_pos)
        while widget is not None and widget is not self:
            if isinstance(widget, TreeNode):
                return widget
            widget = widget.parentWidget()
        return None

    # ---- loading ---------------------------------------------------------

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._tree is None:
            self.reload()

    def reload(self) -> None:
        """Ask for the roots again; folders that are open stay open if they remain."""
        expanded = self.expanded_paths()
        selected = self.selected_path()
        for node in self._roots:
            node.setParent(None)
            node.deleteLater()
        self._nodes.clear()
        self._roots.clear()
        self._selected = None
        self._tree = self._tree_source()
        if self._show_hidden:
            self._tree.set_show_hidden(True)
        roots = self._tree.list_roots()
        self._root_keys = [(root.virtual, root.online) for root in roots]
        for root in roots:
            self._add_root(root)
        self.restore(expanded, selected)

    # ---- refresh ---------------------------------------------------------

    def refresh(self) -> None:
        """List every opened folder again. Open folders and the selection stay."""
        self.header.refresh_button.spin()
        if self._tree is None:
            self.reload()
            return
        self._tree.refresh_all()
        roots = [(root.virtual, root.online) for root in self._tree.list_roots()]
        if roots != self._root_keys:
            self.reload()
            return
        self._redraw_loaded()

    def refresh_folder(self, folder: str) -> None:
        """Read one opened folder again and redraw its rows. Others stay as they are."""
        if self._tree is None:
            return
        try:
            cleaned = normalize_virtual_path(folder)
            self._tree.refresh(cleaned)
        except (StorePathError, OSError):
            return
        node = self._nodes.get(cleaned)
        if node is None or not node.loaded:
            return
        self._redraw_children(node)
        self._changed()

    def forget(self, virtual: str) -> None:
        """A path that no longer exists: its folder is read again, the row removed."""
        try:
            self.refresh_folder(parent_virtual(virtual))
        except StorePathError:
            return
        node = self._nodes.get(virtual)
        if node is None or node.parent_node is None:
            return
        parent = node.parent_node
        parent.child_nodes.remove(node)
        self._drop(node)
        self._rebuild_body(parent, parent.child_nodes, parent.row.depth + 1)
        self._changed()

    def note_move(self, old: str, new: str) -> None:
        """Point open rows at `new` before the folder redraw, and keep the selection."""
        if self._tree is None:
            return
        selected = self.selected_path()
        follow = moved_path(selected, old, new) if selected else None
        self._follow_path = follow or ""
        self._retarget_nodes(old, new)

    def _retarget_nodes(self, old: str, new: str) -> None:
        for path, node in list(self._nodes.items()):
            updated = moved_path(path, old, new)
            if updated is None or updated == path:
                continue
            self._nodes.pop(path, None)
            node.row.virtual = updated
            node.row.name = updated.rsplit("/", 1)[-1] or updated
            node.row.update()
            self._nodes[updated] = node

    def _on_folder_changed(self, folder: str) -> None:
        self.refresh_folder(folder)
        follow = self._follow_path
        if not follow:
            return
        self._follow_path = ""
        node = self.node(follow)
        if node is None:
            self.reveal(follow)
            return
        self.select(node)

    def show_hidden(self) -> bool:
        return self._show_hidden

    def set_show_hidden(self, show: bool) -> None:
        """Backups and .DS_Store rows appear or go. Denied names never appear."""
        if show != self.header.hidden_button.isChecked():
            self.header.hidden_button.setChecked(show)
            return
        self._show_hidden = show
        if self._tree is not None:
            self._tree.set_show_hidden(show)
            self._redraw_loaded()
        self._changed()

    def _hidden_toggled(self, show: bool) -> None:
        self.set_show_hidden(show)

    def _add_root(self, root: Root) -> None:
        row = TreeRow(root.label, root.virtual, True, 0, root.online)
        node = self._make_node(row, None)
        self._roots.append(node)
        self._column.insertWidget(self._column.count() - 1, node)
        if root.online:
            return
        node.set_open(True, animated=False)
        node.body_layout.addWidget(self._hint(root.note, 0))

    def _make_node(self, row: TreeRow, parent: TreeNode | None) -> TreeNode:
        node = TreeNode(row, parent)
        self._nodes[row.virtual] = node
        row.clicked.connect(lambda node=node: self._clicked(node))
        if self._drop_zone is not None:
            self._drop_zone.watch(row)
        row.context_requested.connect(lambda pos, node=node: self.popup_menu(node, pos))
        return node

    def _hint(self, text: str, depth: int) -> QLabel:
        label = QLabel(text)
        label.setObjectName("hint")
        indent = depth * GUI_FILES_INDENT + GUI_FILES_PAD
        indent += GUI_FILES_CHEVRON_PX + GUI_FILES_PAD
        label.setContentsMargins(indent, 0, 0, TOKENS.spacing.xs)
        return label

    def _load_children(self, node: TreeNode) -> bool:
        assert self._tree is not None
        try:
            entries = self._tree.list_children(node.row.virtual)
        except StorePathError:
            return False
        depth = node.row.depth + 1
        for entry in entries:
            row = TreeRow(entry.name, entry.virtual, entry.is_dir, depth, True, True)
            child = self._make_node(row, node)
            node.child_nodes.append(child)
            node.body_layout.addWidget(child)
        if not entries:
            node.body_layout.addWidget(self._hint(GUI_FILES_EMPTY, depth))
        node.loaded = True
        return True

    # ---- expand and select ----------------------------------------------

    def expand(self, node: TreeNode, animated: bool = True) -> bool:
        """Open a folder, listing it the first time only. False when it stays shut."""
        if node.expanded:
            return True
        if not node.row.expandable:
            return False
        if not node.loaded and not self._load_children(node):
            return False
        node.set_open(True, animated)
        self._changed()
        return True

    def collapse(self, node: TreeNode) -> None:
        if not node.expanded:
            return
        if self._selected is not None and self._inside(self._selected, node):
            self.select(node)
        node.set_open(False)
        self._changed()

    def toggle(self, node: TreeNode) -> None:
        if node.expanded:
            self.collapse(node)
            return
        self.expand(node)

    def select(self, node: TreeNode) -> None:
        """Mark one row; it stays marked until another row is chosen."""
        if self._selected is not None and self._selected is not node:
            self._selected.row.set_selected(False, False)
        self._selected = node
        node.row.set_selected(True, self.hasFocus())
        self.ensureWidgetVisible(node.row)
        self._changed()

    def selected_node(self) -> TreeNode | None:
        return self._selected

    def node(self, virtual: str) -> TreeNode | None:
        return self._nodes.get(virtual)

    def _inside(self, node: TreeNode, ancestor: TreeNode) -> bool:
        while node.parent_node is not None:
            node = node.parent_node
            if node is ancestor:
                return True
        return False

    def _clicked(self, node: TreeNode) -> None:
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self.select(node)
        if node.row.is_dir:
            self.toggle(node)
            return
        self.file_activated.emit(node.row.virtual)

    def _changed(self) -> None:
        if not self._quiet:
            self.state_changed.emit()

    # ---- persistence -----------------------------------------------------

    def expanded_paths(self) -> list[str]:
        return [path for path, node in self._nodes.items() if node.expanded]

    def selected_path(self) -> str:
        return self._selected.row.virtual if self._selected else ""

    def restore(self, expanded: list[str], selected: str) -> None:
        """Re-open saved virtual paths; any the tree no longer returns are dropped."""
        if self._tree is None:
            self.reload()
        self._quiet = True
        try:
            for path in sorted(expanded, key=lambda item: item.count("/")):
                node = self._nodes.get(path)
                if node is not None:
                    self.expand(node, animated=False)
            target = self._nodes.get(selected)
            if target is not None:
                self.select(target)
        finally:
            self._quiet = False

    def reveal(self, virtual: str) -> None:
        """Open every parent folder of a virtual path and select it."""
        parents = []
        prefix = ""
        for part in [part for part in virtual.split("/") if part][:-1]:
            prefix = f"{prefix}/{part}"
            parents.append(prefix)
        self.restore(parents, virtual)
        self._changed()

    # ---- keyboard --------------------------------------------------------

    def _visible(self) -> list[TreeNode]:
        rows: list[TreeNode] = []

        def walk(node: TreeNode) -> None:
            rows.append(node)
            if node.expanded:
                for child in node.child_nodes:
                    walk(child)

        for root in self._roots:
            walk(root)
        return rows

    def focusInEvent(self, event: QFocusEvent) -> None:  # noqa: N802
        super().focusInEvent(event)
        if self._selected is None and event.reason() in _FOCUS_TAB_REASONS:
            rows = self._visible()
            if rows:
                self.select(rows[0])
        if self._selected is not None:
            self._selected.row.set_selected(True, True)

    def focusOutEvent(self, event: QFocusEvent) -> None:  # noqa: N802
        super().focusOutEvent(event)
        if self._selected is not None:
            self._selected.row.set_selected(True, False)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        key = event.key()
        rows = self._visible()
        if not rows:
            super().keyPressEvent(event)
            return
        current = self._selected
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self._step(rows, current, 1 if key == Qt.Key.Key_Down else -1)
        elif key == Qt.Key.Key_Right and current is not None:
            self._right(current)
        elif key == Qt.Key.Key_Left and current is not None:
            self._left(current)
        elif key in _TOGGLE_KEYS and current is not None:
            if current.row.is_dir:
                self.toggle(current)
            else:
                self.file_activated.emit(current.row.virtual)
        elif event.text().isprintable() and event.text().strip():
            self._jump(rows, current, event.text())
        else:
            super().keyPressEvent(event)
            return
        event.accept()

    def _step(self, rows: list[TreeNode], current: TreeNode | None, delta: int) -> None:
        if current is None:
            self.select(rows[0] if delta > 0 else rows[-1])
            return
        index = rows.index(current) + delta
        if 0 <= index < len(rows):
            self.select(rows[index])

    def _right(self, node: TreeNode) -> None:
        if not node.row.is_dir:
            return
        if not node.expanded:
            self.expand(node)
            return
        if node.child_nodes:
            self.select(node.child_nodes[0])

    def _left(self, node: TreeNode) -> None:
        if node.expanded:
            self.collapse(node)
            return
        if node.parent_node is not None:
            self.select(node.parent_node)

    def _jump(self, rows: list[TreeNode], current: TreeNode | None, text: str) -> None:
        now = time.monotonic()
        fresh = now - self._typed_at > GUI_FILES_TYPE_RESET_S
        self._typed = text.casefold() if fresh else self._typed + text.casefold()
        self._typed_at = now
        start = rows.index(current) if current in rows else -1
        # A single letter moves on to the next match; a longer prefix may stay.
        first = start + 1 if len(self._typed) == 1 else max(start, 0)
        ordered = rows[first:] + rows[:first]
        for node in ordered:
            if node.row.name.casefold().startswith(self._typed):
                self.select(node)
                return
