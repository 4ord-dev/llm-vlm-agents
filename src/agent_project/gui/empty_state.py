"""Greeting and suggestion chips shown while a chat has no messages."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from agent_project.consts import GUI_GREETING, GUI_GREETING_SUB, GUI_SUGGESTIONS
from agent_project.gui.motion import fade_in
from agent_project.gui.presenter import WhyCard
from agent_project.gui.theme import TOKENS


class EmptyState(QWidget):
    suggested = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._faded_in = False
        greeting = QLabel(GUI_GREETING)
        greeting.setObjectName("greeting")
        sub = QLabel(GUI_GREETING_SUB)
        sub.setObjectName("greeting-sub")
        layout = QVBoxLayout(self)
        self._layout = layout
        layout.setSpacing(TOKENS.spacing.md)
        layout.addStretch(1)
        layout.addWidget(greeting, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(sub, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(TOKENS.spacing.lg)
        self.chips: list[QPushButton] = []
        for rows in (GUI_SUGGESTIONS[:2], GUI_SUGGESTIONS[2:]):
            row = QHBoxLayout()
            row.setSpacing(TOKENS.spacing.sm)
            row.addStretch(1)
            for text in rows:
                chip = QPushButton(text)
                chip.setObjectName("suggestion")
                chip.setCursor(Qt.CursorShape.PointingHandCursor)
                chip.clicked.connect(
                    lambda _c=False, value=text: self.suggested.emit(value)
                )
                self.chips.append(chip)
                row.addWidget(chip)
            row.addStretch(1)
            layout.addLayout(row)
        self._why = WhyCard()
        layout.addWidget(self._why, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(2)

    def set_insets(self, top: int, bottom: int) -> None:
        """Centre the greeting in the space between the top bar and composer."""
        self._layout.setContentsMargins(0, top, 0, bottom)

    def set_presenter(self, on: bool) -> None:
        self._why.setVisible(on)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        if self._faded_in:
            return
        self._faded_in = True
        fade_in(self)
