"""Glass choices for the file tree: name taken, trust, delete."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from agent_project.files.ops import CHOICE_CANCEL as OPS_CANCEL
from agent_project.files.ops import CHOICE_KEEP as OPS_KEEP
from agent_project.files.ops import CHOICE_REPLACE as OPS_REPLACE
from agent_project.gui.file_tree_consts import (
    CHOICE_CANCEL,
    CHOICE_FILE,
    CHOICE_PATH,
    CHOICE_TRASH,
    DIALOG_WIDTH,
    LABEL_CANCEL,
    LABEL_KEEP_BOTH,
    LABEL_MOVE_TO_TRASH,
    LABEL_REPLACE,
    TEXT_DELETE,
    TEXT_DELETE_FOLDER,
    TEXT_EXISTS,
    TEXT_TRUST,
    TITLE_DELETE,
    TITLE_EXISTS,
    TITLE_TRUST,
    TRUST_PATH_GAP,
)
from agent_project.gui.glass_dialog import GlassDialog
from agent_project.gui.viewer_consts import LABEL_TRUST_FILE, LABEL_TRUST_PATH

Buttons = tuple[tuple[str, str], ...]


class ChoiceDialog(GlassDialog):
    """A message and a row of buttons. The last button is the way out."""

    def __init__(
        self, parent: QWidget | None, title: str, text: str, buttons: Buttons
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(DIALOG_WIDTH)
        self.choice = buttons[-1][1]
        body = QLabel(text)
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        row = QHBoxLayout()
        row.addStretch(1)
        self.buttons: dict[str, QPushButton] = {}
        for label, value in buttons:
            button = QPushButton(label)
            button.clicked.connect(lambda _checked=False, v=value: self._pick(v))
            row.addWidget(button)
            self.buttons[value] = button
        layout = QVBoxLayout(self)
        layout.addWidget(body)
        layout.addLayout(row)

    def _pick(self, value: str) -> None:
        self.choice = value
        self.accept()


def ask(parent: QWidget | None, title: str, text: str, buttons: Buttons) -> str:
    """Show the choice and return the value of the button pressed."""
    dialog = ChoiceDialog(parent, title, text, buttons)
    try:
        dialog.exec()
        return dialog.choice
    finally:
        dialog.deleteLater()


def ask_conflict(parent: QWidget | None, name: str) -> str:
    """The FileOps choice for a taken name: replace, keep or cancel."""
    buttons = (
        (LABEL_REPLACE, OPS_REPLACE),
        (LABEL_KEEP_BOTH, OPS_KEEP),
        (LABEL_CANCEL, OPS_CANCEL),
    )
    return ask(parent, TITLE_EXISTS, TEXT_EXISTS.format(name=name), buttons)


def ask_trust(parent: QWidget | None, name: str, folder: str) -> str:
    """CHOICE_FILE, CHOICE_PATH or CHOICE_CANCEL."""
    buttons = (
        (LABEL_TRUST_FILE, CHOICE_FILE),
        (f"{LABEL_TRUST_PATH}{TRUST_PATH_GAP}{folder}", CHOICE_PATH),
        (LABEL_CANCEL, CHOICE_CANCEL),
    )
    return ask(parent, TITLE_TRUST, TEXT_TRUST.format(name=name), buttons)


def confirm_delete(parent: QWidget | None, name: str, is_dir: bool) -> bool:
    """True when the user chose Move to Trash."""
    text = (TEXT_DELETE_FOLDER if is_dir else TEXT_DELETE).format(name=name)
    buttons = (
        (LABEL_MOVE_TO_TRASH, CHOICE_TRASH),
        (LABEL_CANCEL, CHOICE_CANCEL),
    )
    return ask(parent, TITLE_DELETE, text, buttons) == CHOICE_TRASH
