"""Transparent top bar: model pill in the centre, workspace and Share on the right."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from agent_project.consts import GUI_EXPORT_PILL, GUI_PILL_ARROW
from agent_project.gui.model_pill import ModelPill
from agent_project.gui.popups import GlassMenu
from agent_project.gui.theme import TOKENS


class TopBar(QWidget):
    """No chrome: three floating pills over the window backdrop."""

    def __init__(self, export_actions: list[QAction]) -> None:
        super().__init__()
        self.model_pill = ModelPill()
        self.share_pill = QPushButton(f"{GUI_EXPORT_PILL} {GUI_PILL_ARROW}")
        self.share_pill.setObjectName("pill")
        self._share_menu = GlassMenu(self)
        for action in export_actions:
            self._share_menu.addAction(action)
        self.share_pill.setMenu(self._share_menu)
        self.workspace_pill = QPushButton()
        self.workspace_pill.setObjectName("pill")
        self.workspace_pill.setEnabled(False)
        self.workspace_pill.hide()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(TOKENS.spacing.sm)
        left = QWidget()
        right = QWidget()
        right_layout = QHBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(TOKENS.spacing.sm)
        right_layout.addStretch(1)
        right_layout.addWidget(self.workspace_pill)
        right_layout.addWidget(self.share_pill)
        layout.addWidget(left, 1)
        layout.addWidget(self.model_pill, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(right, 1)
        self.set_height(TOKENS.layout.titlebar_min)

    def set_height(self, height: int) -> None:
        self.setFixedHeight(height)

    def set_workspace(self, name: str | None) -> None:
        self.workspace_pill.setVisible(bool(name))
        self.workspace_pill.setText(name or "")
