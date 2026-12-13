"""Redraw the rows of a folder from the tree's latest listing.

A row that is still listed keeps its widget, so an open child folder stays open
and the selection stays on it. Rows that are gone are dropped; new ones appear.
"""

from __future__ import annotations

from agent_project.consts import GUI_FILES_EMPTY
from agent_project.gui.file_tree_rows import TreeNode, TreeRow


class FolderRedraw:
    """Mixin for FileTreePanel: needs `_tree`, `_nodes`, `_selected`, `_make_node`."""

    def _redraw_children(self, node: TreeNode) -> None:
        entries = self._tree.loaded(node.row.virtual)
        depth = node.row.depth + 1
        existing = {child.row.virtual: child for child in node.child_nodes}
        kept: list[TreeNode] = []
        for entry in entries:
            child = existing.pop(entry.virtual, None)
            if child is not None and child.row.is_dir != entry.is_dir:
                self._drop(child)
                child = None
            if child is None:
                row = TreeRow(
                    entry.name, entry.virtual, entry.is_dir, depth, True, True
                )
                child = self._make_node(row, node)
            kept.append(child)
        for gone in existing.values():
            self._drop(gone)
        self._rebuild_body(node, kept, depth)

    def _rebuild_body(self, node: TreeNode, kept: list[TreeNode], depth: int) -> None:
        layout = node.body_layout
        while layout.count():
            widget = layout.takeAt(0).widget()
            if widget is not None and widget not in kept:
                widget.setParent(None)
                widget.deleteLater()
        node.child_nodes = kept
        for child in kept:
            layout.addWidget(child)
        if not kept:
            layout.addWidget(self._hint(GUI_FILES_EMPTY, depth))

    def _drop(self, node: TreeNode) -> None:
        for child in list(node.child_nodes):
            self._drop(child)
        node.child_nodes = []
        if self._selected is node:
            self._selected = None
        if self._nodes.get(node.row.virtual) is node:
            del self._nodes[node.row.virtual]
        node.setParent(None)
        node.deleteLater()

    def _redraw_loaded(self) -> None:
        """Every folder the panel has opened, shallowest first."""
        folders = [node for node in self._nodes.values() if node.loaded]
        for node in sorted(folders, key=lambda item: item.row.depth):
            if self._nodes.get(node.row.virtual) is node:
                self._redraw_children(node)
        self._changed()
