"""Spot a key that tries to change text in a view that only reads."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtGui import QKeyEvent, QKeySequence

# A window shortcut (Paste) may swallow the key press, but the override comes first.
_KEY_EVENTS = (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride)
_EDIT_KEYS = (Qt.Key.Key_Backspace, Qt.Key.Key_Delete)
_SHORTCUT_MODIFIERS = (
    Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier
)
_EDIT_SEQUENCES = (QKeySequence.StandardKey.Paste, QKeySequence.StandardKey.Cut)


def is_edit_attempt(event: QKeyEvent) -> bool:
    """Typing, paste, cut, Delete or Backspace. Navigation, selection and copy are not.

    A held key counts once: auto-repeats are not attempts.
    """
    if event.isAutoRepeat():
        return False
    if any(event.matches(sequence) for sequence in _EDIT_SEQUENCES):
        return True
    if event.key() in _EDIT_KEYS:
        return True
    if event.modifiers() & _SHORTCUT_MODIFIERS:
        return False
    text = event.text()
    return bool(text) and text.isprintable() and not text.isspace()


class ReadingKeys(QObject):
    """Install on widgets as an event filter. It never consumes a key."""

    attempted = Signal()

    def __init__(self, parent: QObject, is_reading: Callable[[], bool]) -> None:
        super().__init__(parent)
        self._is_reading = is_reading

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() not in _KEY_EVENTS or not isinstance(event, QKeyEvent):
            return False
        if is_edit_attempt(event) and self._is_reading():
            self.attempted.emit()
        return False
