"""Drag the window from empty chrome, and zoom it on double-click.

The title-bar strip is Qt content, so macOS never sees a mouse-down there. This
filter turns a press on a non-interactive spot into a native window move.
"""

from __future__ import annotations

import importlib
import sys

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractScrollArea,
    QLineEdit,
    QTextEdit,
    QWidget,
)

from agent_project.consts import (
    DOUBLE_CLICK_ACTION_KEY,
    DOUBLE_CLICK_MAXIMIZE,
    DOUBLE_CLICK_MINIMIZE,
    DOUBLE_CLICK_NONE,
    NO_DRAG_PROPERTY,
)

_INTERACTIVE = (QAbstractButton, QLineEdit, QTextEdit, QAbstractScrollArea)


def is_interactive(widget: QWidget | None) -> bool:
    """True when a press on this widget belongs to the widget, not to the window."""
    while widget is not None:
        if widget.property(NO_DRAG_PROPERTY):
            return True
        if isinstance(widget, _INTERACTIVE):
            return True
        widget = widget.parentWidget() if widget.parentWidget() is not widget else None
    return False


def double_click_action() -> str:
    """The macOS 'double-click a window title bar' preference. Maximize elsewhere."""
    if sys.platform != "darwin":
        return DOUBLE_CLICK_MAXIMIZE
    try:
        foundation = importlib.import_module("Foundation")
        defaults = foundation.NSUserDefaults.standardUserDefaults()
        value = defaults.stringForKey_(DOUBLE_CLICK_ACTION_KEY)
    except Exception:  # noqa: BLE001 - pyobjc is optional
        return DOUBLE_CLICK_MAXIMIZE
    return str(value) if value else DOUBLE_CLICK_MAXIMIZE


class DragRegion(QObject):
    """Event filter: press on empty space moves the window, double-click zooms."""

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self._window = window

    def watch(self, widget: QWidget) -> None:
        widget.installEventFilter(self)

    def zoom(self) -> None:
        action = double_click_action()
        if action == DOUBLE_CLICK_NONE:
            return
        if action == DOUBLE_CLICK_MINIMIZE:
            self._window.showMinimized()
            return
        if self._window.isMaximized():
            self._window.showNormal()
            return
        self._window.showMaximized()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() not in (
            QEvent.Type.MouseButtonPress,
            QEvent.Type.MouseButtonDblClick,
        ):
            return False
        if not isinstance(event, QMouseEvent):
            return False
        if event.button() != Qt.MouseButton.LeftButton:
            return False
        if not isinstance(watched, QWidget):
            return False
        if is_interactive(watched.childAt(event.position().toPoint())):
            return False
        if is_interactive(watched):
            return False
        if event.type() == QEvent.Type.MouseButtonDblClick:
            self.zoom()
            return True
        handle = self._window.windowHandle()
        if handle is None:
            return False
        handle.startSystemMove()
        return True
