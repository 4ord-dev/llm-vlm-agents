"""The file viewer page: a rounded glass box that takes the place of the chat."""

from __future__ import annotations

from PySide6.QtCore import QMargins, Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from agent_project.files.viewer import OpenFile
from agent_project.gui.panels import GlassPanel
from agent_project.gui.theme import TOKENS
from agent_project.gui.viewer_body import build_body
from agent_project.gui.viewer_consts import VIEWER_BACK


class ViewerPage(QWidget):
    """Margins stay put; the content scrolls inside the box."""

    back_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._body: QWidget | None = None
        self.back_button = QPushButton(VIEWER_BACK)
        self.back_button.setObjectName("pill")
        self.back_button.clicked.connect(self.back_requested.emit)
        header = QHBoxLayout()
        header.addWidget(self.back_button)
        header.addStretch(1)
        self.box = GlassPanel(TOKENS.radii.panel)
        self._box_layout = QVBoxLayout(self.box)
        inner = TOKENS.spacing.md
        self._box_layout.setContentsMargins(inner, inner, inner, inner)
        self._box_layout.setSpacing(TOKENS.spacing.sm)
        self._box_layout.addLayout(header)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(self._margin(0))
        self._layout.addWidget(self.box)

    @staticmethod
    def _margin(top: int) -> QMargins:
        side = TOKENS.spacing.lg
        return QMargins(side, top + side, side, side)

    def set_top_inset(self, top: int) -> None:
        """Keep the box clear of the window's top bar."""
        self._layout.setContentsMargins(self._margin(top))

    def show_file(self, opened: OpenFile, text: str) -> None:
        """Swap in the body for this file."""
        self.clear()
        self._body = build_body(opened, text)
        self._box_layout.addWidget(self._body, 1)

    def body(self) -> QWidget | None:
        return self._body

    def clear(self) -> None:
        if self._body is None:
            return
        self._body.setParent(None)
        self._body.deleteLater()
        self._body = None
