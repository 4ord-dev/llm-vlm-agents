"""The in-chat grant card: Allow once or Block, then a one-line system note."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from agent_project.gui.confirm_dialog import (
    _ACTION_TEXT,
    _DEFAULT_SUBJECT_LABEL,
    _SUBJECT_LABEL,
)
from agent_project.gui.grant_text import (
    GRANT_ALLOW,
    GRANT_ALLOWED,
    GRANT_BLOCK,
    GRANT_BLOCKED,
    GRANT_GOAL_LABEL,
    GRANT_NO_GOAL,
    GRANT_TITLE,
    GRANT_TOOL_LABEL,
    GRANT_WHAT_LABEL,
    grant_what,
)
from agent_project.gui.theme import TOKENS


def grant_line(action: str, subject: str, allowed: bool) -> str:
    """The system line that records the owner's decision."""
    template = GRANT_ALLOWED if allowed else GRANT_BLOCKED
    return template.format(tool=action, subject=subject)


def _field(label: str, value: str) -> QLabel:
    text = QLabel(f"<b>{label}</b><br>{_escape(value)}")
    text.setTextFormat(Qt.TextFormat.RichText)
    text.setWordWrap(True)
    text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return text


def _escape(value: str) -> str:
    escaped = value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return escaped.replace("\n", "<br>")


class GrantCard(QWidget):
    """Asks once; after the answer only the system line stays."""

    decided = Signal(bool)

    def __init__(
        self, action: str, subject: str, goal: str, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.action = action
        self.subject = subject
        self.line = ""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.frame = QFrame()
        self.frame.setObjectName("grant-card")
        margin = TOKENS.spacing.md
        layout = QVBoxLayout(self.frame)
        layout.setContentsMargins(margin, margin, margin, margin)
        layout.setSpacing(TOKENS.spacing.sm)
        title = QLabel(GRANT_TITLE)
        title.setObjectName("section-title")
        layout.addWidget(title)
        what = grant_what(action, subject) or _ACTION_TEXT.get(
            action, f"Run the sensitive tool `{action}`."
        )
        subject_label = _SUBJECT_LABEL.get(action, _DEFAULT_SUBJECT_LABEL)
        layout.addWidget(_field(GRANT_WHAT_LABEL, what))
        layout.addWidget(_field(GRANT_TOOL_LABEL, action))
        layout.addWidget(_field(subject_label, subject))
        layout.addWidget(_field(GRANT_GOAL_LABEL, goal.strip() or GRANT_NO_GOAL))
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.block_button = QPushButton(GRANT_BLOCK)
        self.allow_button = QPushButton(GRANT_ALLOW)
        self.block_button.clicked.connect(self.block)
        self.allow_button.clicked.connect(self.allow)
        buttons.addWidget(self.block_button)
        buttons.addWidget(self.allow_button)
        layout.addLayout(buttons)
        self.note = QLabel()
        self.note.setObjectName("system-line")
        self.note.setWordWrap(True)
        self.note.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.note.hide()
        outer.addWidget(self.frame)
        outer.addWidget(self.note)

    @property
    def is_open(self) -> bool:
        return not self.line

    def allow(self) -> None:
        self._decide(True)

    def block(self) -> None:
        self._decide(False)

    def _decide(self, allowed: bool) -> None:
        """Collapse into the system line. Only the first answer counts."""
        if self.line:
            return
        self.line = grant_line(self.action, self.subject, allowed)
        self.note.setText(self.line)
        self.frame.hide()
        self.note.show()
        self.decided.emit(allowed)
