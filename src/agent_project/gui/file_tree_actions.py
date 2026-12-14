"""What the file tree context menu does: create, rename, delete, copy paths."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import shiboken6
from PySide6.QtWidgets import QApplication

from agent_project.consts import DELETE_PERMANENT
from agent_project.devices.hub import DeviceHub
from agent_project.files.ops import (
    OP_CANCELLED,
    OP_OK,
    FileOps,
    OpResult,
)
from agent_project.files.tree import KIND_LOCAL, parent_virtual
from agent_project.files.viewer import TrustStore
from agent_project.gui import file_tree_dialogs as dialogs
from agent_project.gui.file_tree_consts import (
    DEFAULT_FILE_NAME,
    DEFAULT_FOLDER_NAME,
    FAILED_MESSAGE,
    ITEM_COPY_REAL,
    ITEM_COPY_VIRTUAL,
    ITEM_DELETE,
    ITEM_NEW_FILE,
    ITEM_NEW_FOLDER,
    ITEM_OPEN,
    ITEM_RENAME,
    ITEM_REVEAL,
)
from agent_project.gui.file_tree_edit import InlineEdit
from agent_project.gui.file_tree_menu import build_menu, menu_states
from agent_project.gui.file_tree_rows import TreeNode, TreeRow
from agent_project.gui.file_tree_runner import OpRunner
from agent_project.gui.open_actions import reveal_host
from agent_project.gui.popups import GlassMenu
from agent_project.mounts import StorePathError

if TYPE_CHECKING:
    from agent_project.gui.file_tree_panel import FileTreePanel

CreateCall = Callable[[FileOps, str, str], OpResult]


@dataclass(frozen=True)
class TreeServices:
    """What the window lends the tree: its store, hub and the viewer's trust."""

    ops_source: Callable[[], FileOps]
    trust_source: Callable[[], TrustStore]
    on_trusted: Callable[[], None]
    hub_source: Callable[[], DeviceHub | None]
    notice: Callable[[str], None]


class TreeActions:
    """The context menu of one FileTreePanel and the edits it starts."""

    def __init__(self, panel: FileTreePanel, services: TreeServices) -> None:
        self._panel = panel
        self._services = services
        self.runner = OpRunner(
            panel,
            services.trust_source,
            services.on_trusted,
            self._is_folder,
        )

    # ---- menu ------------------------------------------------------------

    def menu_for(self, node: TreeNode) -> GlassMenu:
        """The glass menu for one row. Items the root cannot do are disabled."""
        row = node.row
        folder = row.virtual if row.is_dir else parent_virtual(row.virtual)
        states = menu_states(
            self._panel.tree(),
            self._services.hub_source(),
            row.virtual,
            folder,
            is_dir=row.is_dir,
            is_root=node.parent_node is None,
        )
        handlers: dict[str, Callable[[], None]] = {
            ITEM_NEW_FILE: lambda: self.new_item(node, directory=False),
            ITEM_NEW_FOLDER: lambda: self.new_item(node, directory=True),
            ITEM_RENAME: lambda: self.rename(node),
            ITEM_DELETE: lambda: self.delete(node),
            ITEM_COPY_VIRTUAL: lambda: self.copy_virtual(node),
            ITEM_COPY_REAL: lambda: self.copy_real(node),
            ITEM_REVEAL: lambda: self.reveal(node),
            ITEM_OPEN: lambda: self._panel.file_activated.emit(row.virtual),
        }
        return build_menu(self._panel, states, handlers)

    # ---- create ----------------------------------------------------------

    def new_item(self, node: TreeNode, *, directory: bool) -> None:
        """Open a row for a new name in the folder; nothing exists until Enter."""
        folder_node = node if node.row.is_dir else node.parent_node
        if folder_node is None or not self._panel.expand(folder_node, animated=False):
            return
        name = DEFAULT_FOLDER_NAME if directory else DEFAULT_FILE_NAME
        row = TreeRow(name, "", directory, folder_node.row.depth + 1, False)
        folder_node.body_layout.insertWidget(0, row)
        folder = folder_node.row.virtual

        def create(ops: FileOps, new_name: str, choice: str) -> OpResult:
            if directory:
                return ops.create_folder(folder, new_name, choice)
            return ops.create_file(folder, new_name, choice)

        self._edit(row, name, create, creating=True)

    # ---- rename ----------------------------------------------------------

    def rename(self, node: TreeNode) -> None:
        """Edit the name in its own row. An unchanged name closes the edit."""
        row = node.row
        virtual = row.virtual

        def change(ops: FileOps, new_name: str, choice: str) -> OpResult:
            return ops.rename(virtual, new_name, choice)

        self._edit(row, row.name, change, creating=False)

    def _edit(
        self,
        row: TreeRow,
        text: str,
        call: CreateCall,
        *,
        creating: bool,
    ) -> None:
        editor = row.begin_edit(text)
        editor.committed.connect(
            lambda name: self._committed(
                row, editor, (name, text), call, creating=creating
            )
        )
        editor.cancelled.connect(lambda: self._close(row, creating))

    def _committed(
        self,
        row: TreeRow,
        editor: InlineEdit,
        names: tuple[str, str],
        call: CreateCall,
        *,
        creating: bool,
    ) -> None:
        name, original = names
        if name == original and not creating:
            self._close(row, creating)
            return
        ops = self._services.ops_source()
        result = self.runner.run(lambda choice: call(ops, name, choice))
        if result.status == OP_CANCELLED:
            self._close(row, creating)
            return
        if result.status != OP_OK:
            row.set_error(result.message or FAILED_MESSAGE)
            editor.rearm()
            return
        self._close(row, creating)
        self._select(result.path)

    def _close(self, row: TreeRow, remove: bool) -> None:
        if not shiboken6.isValid(row):
            return
        row.end_edit()
        if not remove:
            return
        row.hide()
        holder = row.parentWidget()
        if holder is not None:
            holder.layout().removeWidget(row)
        row.deleteLater()

    def _select(self, virtual: str) -> None:
        node = self._panel.node(virtual)
        if node is not None:
            self._panel.select(node)

    # ---- delete ----------------------------------------------------------

    def delete(self, node: TreeNode) -> None:
        """Ask, then move the item to the hidden trash of its root."""
        row = node.row
        if not dialogs.confirm_delete(self._panel, row.name, row.is_dir):
            return
        ops = self._services.ops_source()
        result = self.runner.run(lambda _choice: ops.delete(row.virtual))
        if result.status == OP_CANCELLED:
            return
        if result.status not in (OP_OK, DELETE_PERMANENT):
            self._services.notice(result.message or FAILED_MESSAGE)
            return
        self._select(parent_virtual(row.virtual))

    # ---- paths -----------------------------------------------------------

    def copy_virtual(self, node: TreeNode) -> None:
        QApplication.clipboard().setText(node.row.virtual)

    def copy_real(self, node: TreeNode) -> None:
        """The host path of a local item, the companion path of a device item."""
        try:
            where = self._panel.tree().locate(node.row.virtual)
        except StorePathError as error:
            self._services.notice(str(error) or FAILED_MESSAGE)
            return
        QApplication.clipboard().setText(
            where.host if where.kind == KIND_LOCAL else where.companion
        )

    def reveal(self, node: TreeNode) -> None:
        try:
            where = self._panel.tree().locate(node.row.virtual)
        except StorePathError:
            return
        if where.kind != KIND_LOCAL:
            return
        reveal_host(Path(where.host))

    def _is_folder(self, virtual: str) -> bool:
        node = self._panel.node(virtual)
        return node is not None and node.row.is_dir
