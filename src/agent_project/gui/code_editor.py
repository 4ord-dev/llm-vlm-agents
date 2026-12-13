"""The monospace text box of the file viewer: reads, and edits when asked."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase, QKeyEvent
from PySide6.QtWidgets import QFrame, QPlainTextEdit

from agent_project.gui.viewer_consts import TAB_SPACES

BARE_STYLE = "background: transparent; border: none;"
READING_FLAGS = (
    Qt.TextInteractionFlag.TextSelectableByMouse
    | Qt.TextInteractionFlag.TextSelectableByKeyboard
    | Qt.TextInteractionFlag.LinksAccessibleByMouse
)
_TAB_BLOCKERS = (
    Qt.KeyboardModifier.ControlModifier
    | Qt.KeyboardModifier.AltModifier
    | Qt.KeyboardModifier.MetaModifier
)
TAB_CHARACTER = "\t"
_BOM = "\ufeff"


def buffer_text(raw: str) -> str:
    """What the editor holds: no BOM and `\\n` endings. Saving puts them back."""
    return raw.removeprefix(_BOM).replace("\r\n", "\n").replace("\r", "\n")


class CodeEditor(QPlainTextEdit):
    """Plain text, no wrapping. Tab inserts spaces unless the file uses tabs."""

    def __init__(self) -> None:
        super().__init__()
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet(BARE_STYLE)
        self.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._tab_text = " " * TAB_SPACES
        self.set_editing(False)

    def load(self, text: str) -> None:
        """Replace everything with a fresh, unmodified text. Undo starts over."""
        clean = buffer_text(text)
        self.setPlainText(clean)
        self.document().setModified(False)
        self._tab_text = TAB_CHARACTER if TAB_CHARACTER in clean else " " * TAB_SPACES

    def set_editing(self, editing: bool) -> None:
        """A caret and typing, or a read-only box you can still select from."""
        self.setReadOnly(not editing)
        flags = (
            Qt.TextInteractionFlag.TextEditorInteraction if editing else READING_FLAGS
        )
        self.setTextInteractionFlags(flags)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt naming
        plain_tab = event.key() == Qt.Key.Key_Tab and not (
            event.modifiers() & _TAB_BLOCKERS
        )
        if plain_tab and not self.isReadOnly():
            self.insertPlainText(self._tab_text)
            event.accept()
            return
        super().keyPressEvent(event)
