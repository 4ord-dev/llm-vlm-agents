"""The widget that shows the content of the open file."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QPlainTextEdit, QWidget

from agent_project.files.viewer import OpenFile

_BARE_STYLE = "background: transparent; border: none;"


def build_body(opened: OpenFile, text: str) -> QWidget:
    """Read-only text. A file with no text shows its message instead."""
    edit = QPlainTextEdit()
    edit.setReadOnly(True)
    edit.setFrameShape(QFrame.Shape.NoFrame)
    edit.setStyleSheet(_BARE_STYLE)
    edit.setPlainText(text or opened.message)
    return edit
