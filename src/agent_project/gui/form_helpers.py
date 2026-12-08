"""Small helpers that keep settings pages tight: hint labels and card lists."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QSizePolicy,
)

from agent_project.gui.theme import TOKENS


class HintLabel(QLabel):
    """A wrapped hint that takes no room while it has no text."""

    def __init__(self, text: str = "") -> None:
        super().__init__()
        self.setObjectName("hint")
        self.setWordWrap(True)
        self.setText(text)

    def setText(self, text: str) -> None:  # noqa: N802 - Qt naming
        super().setText(text)
        self.setVisible(bool(text))


def style_card_list(widget: QListWidget) -> None:
    """Glass card look, a fixed height that follows the rows, no inner scroll gap."""
    widget.setObjectName("card-list")
    widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    widget.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)


def fit_list(widget: QListWidget, empty_text: str) -> None:
    """Show an empty-state row when there are no items; size to 1..max rows."""
    if widget.count() == 0:
        row = QListWidgetItem(empty_text)
        row.setFlags(Qt.ItemFlag.NoItemFlags)
        widget.addItem(row)
    layout = TOKENS.layout
    rows = max(1, min(widget.count(), layout.list_max_rows))
    for index in range(widget.count()):
        widget.item(index).setSizeHint(QSize(0, layout.list_row))
    widget.setFixedHeight(rows * layout.list_row + 2 * layout.list_frame)
