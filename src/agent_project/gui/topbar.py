"""Transparent top bar: model pill in the centre, workspace and Share on the right."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from agent_project.consts import GUI_EXPORT_PILL, GUI_PILL_ARROW
from agent_project.gui.glass_pill import GlassPill
from agent_project.gui.icons import set_button_icon
from agent_project.gui.model_pill import ModelPill
from agent_project.gui.popups import GlassMenu
from agent_project.gui.theme import TOKENS
from agent_project.gui.viewer_consts import (
    VIEWER_LOCK_NAME,
    VIEWER_MODE_LABELS,
    VIEWER_MODE_READING,
)

LOCK_ICON = "lock"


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
        self.mode_pill = GlassPill(VIEWER_MODE_READING)
        self.mode_pill.hide()
        self.lock_button = self._build_lock()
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
        right_layout.addWidget(self.mode_pill)
        right_layout.addWidget(self.share_pill)
        layout.addWidget(left, 1)
        centre = QWidget()
        centre_layout = QHBoxLayout(centre)
        centre_layout.setContentsMargins(0, 0, 0, 0)
        centre_layout.setSpacing(TOKENS.spacing.sm)
        centre_layout.addWidget(self.model_pill)
        centre_layout.addWidget(self.lock_button)
        layout.addWidget(centre, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(right, 1)
        self.set_height(TOKENS.layout.titlebar_min)

    @staticmethod
    def _build_lock() -> QPushButton:
        """A round, borderless button with the lock icon; hidden until a file opens."""
        button = QPushButton()
        button.setObjectName(VIEWER_LOCK_NAME)
        size = TOKENS.layout.icon_size + TOKENS.spacing.md
        button.setFixedSize(size, size)
        button.setStyleSheet(
            f"QPushButton {{ border: none; background: transparent;"
            f" border-radius: {size // 2}px; }}"
        )
        set_button_icon(button, LOCK_ICON)
        button.hide()
        return button

    def show_file(self, name: str, editable: bool, trusted: bool) -> None:
        """A file stands in for the chat: its name, and for a file that can be
        edited, the mode button and the lock."""
        self.model_pill.show_file(name)
        self.mode_pill.setVisible(editable)
        self.lock_button.setVisible(editable and not trusted)

    def hide_file(self) -> None:
        self.model_pill.show_model()
        self.mode_pill.hide()
        self.lock_button.hide()

    def set_mode(self, mode: str) -> None:
        """The button shows the mode the file is in."""
        self.mode_pill.setText(VIEWER_MODE_LABELS.get(mode, ""))

    def set_page(self, usage: bool) -> None:
        """Chat: model pill and chat export. Usage: only Share, with usage export."""
        self.model_pill.setVisible(not usage)
        self._share_menu.clear()
        self._share_menu.addActions(
            self._usage_actions if usage else self._chat_actions
        )

    def set_backdrop(self, backdrop) -> None:
        """Blur the transcript under the model pill and Share."""
        for pill in (self.model_pill, self.mode_pill, self.share_pill):
            pill.set_backdrop(backdrop)

    def set_solid(self, solid: bool) -> None:
        for pill in (self.model_pill, self.mode_pill, self.share_pill):
            pill.set_solid(solid)

    def set_height(self, height: int) -> None:
        self.setFixedHeight(height)

    def set_workspace(self, name: str | None) -> None:
        self.workspace_pill.setVisible(bool(name))
        self.workspace_pill.setText(name or "")
