"""Move to Trash, Undo, permanent Delete and Empty Trash for the file tree."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from agent_project.consts import DELETE_PERMANENT, TRASH_MOUNT_VIRTUAL
from agent_project.files.ops import OP_CANCELLED, OP_OK
from agent_project.files.tree import KIND_LOCAL, parent_virtual
from agent_project.gui import file_tree_dialogs as dialogs
from agent_project.gui.file_tree_consts import (
    FAILED_MESSAGE,
    LABEL_UNDO,
    TEXT_MOVED_TO_TRASH,
)
from agent_project.gui.file_tree_menu import in_trash
from agent_project.gui.file_tree_rows import TreeNode
from agent_project.gui.file_tree_runner import OpRunner
from agent_project.mounts import StorePathError

if TYPE_CHECKING:
    from agent_project.gui.file_tree_actions import TreeServices
    from agent_project.gui.file_tree_panel import FileTreePanel


def trust_trash(services: TreeServices) -> None:
    """Trash is the app's own bin: once something went in, undo and clean-up are free.

    Without this every Undo would ask for trust in a path the user never chose.
    """
    trust = services.trust_source()
    if trust.is_trusted(TRASH_MOUNT_VIRTUAL):
        return
    trust.trust_path(TRASH_MOUNT_VIRTUAL)
    services.on_trusted()


class TrashActions:
    """What the tree does when an item leaves for Trash or is removed for good."""

    def __init__(
        self, panel: FileTreePanel, services: TreeServices, runner: OpRunner
    ) -> None:
        self._panel = panel
        self._services = services
        self._runner = runner

    def trash(self, node: TreeNode) -> None:
        """Move the item to /trash. No question, except for unsaved editor files."""
        row = node.row
        if node.parent_node is None or in_trash(row.virtual):
            return
        if row.is_dir and self._holds_unsaved(row.virtual):
            if not dialogs.confirm_trash_unsaved(self._panel, row.name):
                return
        ops = self._services.ops_source()
        result = self._runner.run(lambda _choice: ops.trash(row.virtual))
        if result.status == OP_CANCELLED:
            return
        if result.status != OP_OK:
            self._services.notice(result.message or FAILED_MESSAGE)
            return
        trust_trash(self._services)
        self._select(parent_virtual(row.virtual))
        self._services.notice_action(
            TEXT_MOVED_TO_TRASH.format(name=row.name),
            LABEL_UNDO,
            lambda: self.undo(result.path),
        )

    def undo(self, stored: str) -> None:
        """Put a trashed item back where its sidecar says it came from."""
        ops = self._services.ops_source()
        result = self._runner.run(lambda choice: ops.restore(stored, choice))
        if result.status == OP_CANCELLED:
            return
        if result.status != OP_OK:
            self._services.notice(result.message or FAILED_MESSAGE)
            return
        self._panel.reveal(result.path)

    def delete(self, node: TreeNode) -> None:
        """Ask, then remove the item for good."""
        row = node.row
        if node.parent_node is None:
            return
        count = self._contents(row.virtual) if row.is_dir else None
        if not dialogs.confirm_delete(self._panel, row.name, row.is_dir, count):
            return
        ops = self._services.ops_source()
        result = self._runner.run(lambda _choice: ops.delete(row.virtual))
        if result.status == OP_CANCELLED:
            return
        if result.status not in (OP_OK, DELETE_PERMANENT):
            self._services.notice(result.message or FAILED_MESSAGE)
            return
        self._select(parent_virtual(row.virtual))

    def empty_trash(self) -> None:
        """Ask, then remove everything in /trash for good."""
        try:
            count = len(self._panel.tree().list_children(TRASH_MOUNT_VIRTUAL))
        except StorePathError:
            return
        if not count or not dialogs.confirm_empty_trash(self._panel, count):
            return
        result = self._services.ops_source().empty_trash()
        if result.status != DELETE_PERMANENT:
            self._services.notice(result.message or FAILED_MESSAGE)
            return
        self._select(TRASH_MOUNT_VIRTUAL)

    def _holds_unsaved(self, folder: str) -> bool:
        return any(
            path.startswith(f"{folder}/") for path in self._services.unsaved_source()
        )

    def _contents(self, virtual: str) -> int | None:
        """How many items a local folder holds. A device folder is not walked."""
        try:
            where = self._panel.tree().locate(virtual)
        except StorePathError:
            return None
        if where.kind != KIND_LOCAL:
            return None
        return sum(1 for _item in Path(where.host).rglob("*"))

    def _select(self, virtual: str) -> None:
        node = self._panel.node(virtual)
        if node is not None:
            self._panel.select(node)
