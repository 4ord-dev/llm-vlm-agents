"""Asked when the window closes with unsaved files: Save all, Discard or Cancel."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from agent_project.consts import (
    GUI_CONFIRM_WIDTH,
    GUI_QUIT_CANCEL,
    GUI_QUIT_DISCARD,
    GUI_QUIT_MESSAGE,
    GUI_QUIT_SAVE_ALL,
    GUI_QUIT_TITLE,
    TRANSLUCENCY_AUTO,
)
from agent_project.gui.glass_dialog import GlassDialog

CHOICE_CANCEL = "cancel"
CHOICE_DISCARD = "discard"
CHOICE_SAVE_ALL = "save_all"


class QuitDialog(GlassDialog):
    """Lists file names (never host paths). `choice` says which button was used."""

    def __init__(
        self,
        names: list[str],
        parent: QWidget | None = None,
        translucency: str = TRANSLUCENCY_AUTO,
    ) -> None:
        super().__init__(parent, translucency)
        self.choice = CHOICE_CANCEL
        self.setWindowTitle(GUI_QUIT_TITLE)
        self.setMinimumWidth(GUI_CONFIRM_WIDTH)
        listing = "\n".join(f"\u2022 {name}" for name in names)
        self.body = QLabel(f"{GUI_QUIT_MESSAGE}\n\n{listing}")
        self.save_button = QPushButton(GUI_QUIT_SAVE_ALL)
        self.discard_button = QPushButton(GUI_QUIT_DISCARD)
        self.cancel_button = QPushButton(GUI_QUIT_CANCEL)
        self.save_button.clicked.connect(lambda: self._finish(CHOICE_SAVE_ALL))
        self.discard_button.clicked.connect(lambda: self._finish(CHOICE_DISCARD))
        self.cancel_button.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        for button in (self.cancel_button, self.discard_button, self.save_button):
            buttons.addWidget(button)
        layout = QVBoxLayout(self)
        layout.addWidget(self.body)
        layout.addLayout(buttons)

    def _finish(self, choice: str) -> None:
        self.choice = choice
        self.accept()
