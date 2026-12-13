"""What replaces the picture when the SVG source cannot be drawn."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from agent_project.gui.svg_view import SvgProblem
from agent_project.gui.theme import TOKENS
from agent_project.gui.viewer_consts import BODY_NAME
from agent_project.gui.zoom_consts import (
    LABEL_OPEN_EDITING,
    OPEN_EDITING_BUTTON_NAME,
    SVG_ERROR_LINE,
    SVG_ERROR_NAME,
    SVG_ERROR_TITLE,
)


class SvgError(QWidget):
    """The error with its line number, and a button that asks for Editing."""

    edit_requested = Signal()

    def __init__(self, problem: SvgProblem) -> None:
        super().__init__()
        self.setObjectName(BODY_NAME)
        column = QVBoxLayout(self)
        column.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.setSpacing(TOKENS.spacing.sm)
        title = QLabel(SVG_ERROR_TITLE)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        detail = QLabel(
            SVG_ERROR_LINE.format(line=problem.line, message=problem.message)
        )
        detail.setObjectName(SVG_ERROR_NAME)
        detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        detail.setWordWrap(True)
        detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.edit_button = QPushButton(LABEL_OPEN_EDITING)
        self.edit_button.setObjectName(OPEN_EDITING_BUTTON_NAME)
        self.edit_button.clicked.connect(self.edit_requested)
        column.addWidget(title)
        column.addWidget(detail)
        column.addWidget(self.edit_button, 0, Qt.AlignmentFlag.AlignCenter)
