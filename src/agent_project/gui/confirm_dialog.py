"""One-time grant dialog for sensitive tools."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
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
    TOOL_ADD_MCP_SERVER,
    TOOL_CALL_MCP_TOOL,
    TOOL_DELETE_FILE,
    TOOL_REMOVE_MCP_SERVER,
    TOOL_REMOVE_NOTE,
    TOOL_RUN_SHELL,
    TOOL_SET_DESK_MCP,
    TOOL_UPDATE_MCP_SERVER,
    TOOL_UPDATE_NOTE,
    TOOL_WRITE_TEXT_FILE,
    TRANSLUCENCY_AUTO,
)
from agent_project.devices.constants import TOOL_DEVICE_PORTS, UPDATE_ACTION
from agent_project.gui.glass_dialog import GlassDialog
from agent_project.gui.grant_text import grant_what

_ACTION_TEXT = {
    TOOL_DELETE_FILE: "Permanently delete a file from the mounted store.",
    TOOL_REMOVE_NOTE: "Permanently delete a note from the /notes drawer.",
    TOOL_RUN_SHELL: "Run a command inside a mounted folder.",
    TOOL_UPDATE_NOTE: "Overwrite the text of a note in the /notes drawer.",
    TOOL_ADD_MCP_SERVER: "Register an MCP server (it can start a local command).",
    TOOL_UPDATE_MCP_SERVER: "Change an MCP server's command or address.",
    TOOL_REMOVE_MCP_SERVER: "Remove an MCP server from the catalog.",
    TOOL_SET_DESK_MCP: "Switch the local desk MCP server (opens or closes a port).",
    TOOL_CALL_MCP_TOOL: "Call a tool on another MCP server.",
    TOOL_DEVICE_PORTS: "Send one serial command to a paired device.",
    TOOL_WRITE_TEXT_FILE: "Replace the text of an existing .md or .txt file.",
    UPDATE_ACTION: "Send the bundled companion program to a paired device.",
}
_SUBJECT_LABEL = {
    TOOL_RUN_SHELL: "Folder and exact command",
    TOOL_DEVICE_PORTS: "Device, port, command and arguments",
    UPDATE_ACTION: "Device",
}
_DEFAULT_SUBJECT_LABEL = "Files that will be affected"


class ConfirmDialog(GlassDialog):
    def __init__(
        self,
        action: str,
        path: str,
        goal: str,
        parent=None,
        translucency: str = TRANSLUCENCY_AUTO,
    ) -> None:
        super().__init__(parent, translucency)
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
    what = grant_what(action, path) or _ACTION_TEXT.get(
        action, f"Run the sensitive tool `{action}`."
    )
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
