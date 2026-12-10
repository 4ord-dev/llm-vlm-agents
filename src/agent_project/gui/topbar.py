"""Transparent top bar: model pill in the centre, workspace and Share on the right."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from agent_project.consts import GUI_EXPORT_PILL, GUI_PILL_ARROW
from agent_project.gui.glass_pill import GlassPill
from agent_project.gui.model_pill import ModelPill
from agent_project.gui.popups import GlassMenu
from agent_project.gui.theme import TOKENS


class TopBar(QWidget):
    """No chrome: three floating pills over the window backdrop."""

    def __init__(
        self,
        export_actions: list[QAction],
        usage_actions: list[QAction] | None = None,
    ) -> None:
        super().__init__()
        self._chat_actions = export_actions
        self._usage_actions = usage_actions or []
        self.model_pill = ModelPill()
        self.share_pill = GlassPill(f"{GUI_EXPORT_PILL} {GUI_PILL_ARROW}")
        self._share_menu = GlassMenu(self)
        self._share_menu.addActions(export_actions)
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

    def set_page(self, usage: bool) -> None:
        """Chat: model pill and chat export. Usage: only Share, with usage export."""
        self.model_pill.setVisible(not usage)
        self._share_menu.clear()
        self._share_menu.addActions(
            self._usage_actions if usage else self._chat_actions
        )

    def set_backdrop(self, backdrop) -> None:
        """Blur the transcript under the model pill and Share."""
        for pill in (self.model_pill, self.share_pill):
            pill.set_backdrop(backdrop)

    def set_solid(self, solid: bool) -> None:
        for pill in (self.model_pill, self.share_pill):
            pill.set_solid(solid)

    def set_height(self, height: int) -> None:
        self.setFixedHeight(height)

    def set_workspace(self, name: str | None) -> None:
        self.workspace_pill.setVisible(bool(name))
        self.workspace_pill.setText(name or "")
