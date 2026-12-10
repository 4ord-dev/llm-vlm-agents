"""The Insights side panel: a short list of pages that replace the chat."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

from agent_project.consts import GUI_MENU_USAGE
from agent_project.gui.icons import set_button_icon
from agent_project.gui.theme import TOKENS


class MenuPanel(QWidget):
    """One flat row per page; only Usage for now."""

    usage_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.usage_row = QPushButton()
        self.usage_row.setObjectName("menu-row")
        self.usage_row.setCursor(Qt.CursorShape.PointingHandCursor)
        set_button_icon(self.usage_row, "usage")
        self.usage_row.setText(GUI_MENU_USAGE)
        self.usage_row.clicked.connect(self.usage_requested)
        margin = TOKENS.spacing.md
        layout = QVBoxLayout(self)
        layout.setContentsMargins(margin, margin, margin, margin)
        layout.addWidget(self.usage_row)
        layout.addStretch(1)
