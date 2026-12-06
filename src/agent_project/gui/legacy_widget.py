"""Compact, non-executing card for old sessions that stored widget code."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout

from agent_project.consts import (
    HIDE_CODE_LABEL,
    SHOW_CODE_LABEL,
    WIDGET_LEGACY_LABEL,
)


class LegacyWidgetCard(QFrame):
    """Shows the title and, on request, the stored code. Never runs it."""

    def __init__(self, title: str, code: str) -> None:
        super().__init__()
        self.setObjectName("interactive-message")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.addWidget(QLabel(f"{WIDGET_LEGACY_LABEL}: {title.strip() or 'Widget'}"))
        self._code = QPlainTextEdit(code)
        self._code.setObjectName("code")
        self._code.setReadOnly(True)
        self._code.hide()
        self._toggle = QPushButton(SHOW_CODE_LABEL)
        self._toggle.clicked.connect(self._flip)
        layout.addWidget(self._toggle, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self._code)

    def _flip(self) -> None:
        shown = not self._code.isVisible()
        self._code.setVisible(shown)
        self._toggle.setText(HIDE_CODE_LABEL if shown else SHOW_CODE_LABEL)
