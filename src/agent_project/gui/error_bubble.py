"""Inline error message with Retry and, for connection problems, Settings."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from agent_project.consts import ERROR_SETTINGS_HINT


class ErrorBubble(QFrame):
    retry = Signal()
    open_settings = Signal()

    def __init__(self, message: str, settings_hint: bool) -> None:
        super().__init__()
        self.setObjectName("bubble-error")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        text = QLabel(message)
        text.setWordWrap(True)
        layout.addWidget(text)
        buttons = QHBoxLayout()
        retry = QPushButton("Retry")
        retry.clicked.connect(self.retry)
        buttons.addWidget(retry)
        if settings_hint:
            hint = QLabel(ERROR_SETTINGS_HINT)
            hint.setObjectName("hint")
            layout.addWidget(hint)
            settings = QPushButton("Open Settings")
            settings.clicked.connect(self.open_settings)
            buttons.addWidget(settings)
        buttons.addStretch(1)
        layout.addLayout(buttons)
