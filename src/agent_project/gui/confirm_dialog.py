"""One-time grant dialog for sensitive tools."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from agent_project.consts import (
    GUI_CONFIRM_ALLOW,
    GUI_CONFIRM_BLOCK,
    GUI_CONFIRM_TITLE,
    GUI_CONFIRM_WIDTH,
    TOOL_DELETE_FILE,
    TOOL_REMOVE_NOTE,
    TOOL_RUN_SHELL,
)

_ACTION_TEXT = {
    TOOL_DELETE_FILE: "Permanently delete a file from the mounted store.",
    TOOL_REMOVE_NOTE: "Permanently delete a note from the /notes drawer.",
    TOOL_RUN_SHELL: "Run a command inside a mounted folder.",
}
_SUBJECT_LABEL = {TOOL_RUN_SHELL: "Folder and exact command"}
_DEFAULT_SUBJECT_LABEL = "Files that will be affected"


class ConfirmDialog(QDialog):
    def __init__(self, action: str, path: str, goal: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(GUI_CONFIRM_TITLE)
        self.setModal(True)
        self.setMinimumWidth(GUI_CONFIRM_WIDTH)
        body = QLabel(_message(action, path, goal))
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        block = QPushButton(GUI_CONFIRM_BLOCK)
        allow = QPushButton(GUI_CONFIRM_ALLOW)
        block.clicked.connect(self.reject)
        allow.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(block)
        buttons.addWidget(allow)
        layout = QVBoxLayout(self)
        layout.addWidget(body)
        layout.addLayout(buttons)


def _message(action: str, path: str, goal: str) -> str:
    what = _ACTION_TEXT.get(action, f"Run the sensitive tool `{action}`.")
    goal_line = goal.strip() or "(no prompt text)"
    return (
        "The agent is asking for a one-time grant.\n\n"
        f"What it is trying to do:\n{what}\n\n"
        f"Tool: {action}\n\n"
        f"{_SUBJECT_LABEL.get(action, _DEFAULT_SUBJECT_LABEL)}:\n{path}\n\n"
        f"Current goal:\n{goal_line}\n\n"
        "Block leaves everything unchanged. "
        f"{GUI_CONFIRM_ALLOW} applies only to this one call."
    )
