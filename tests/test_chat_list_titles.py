"""A very long chat title elides; the list never scrolls sideways."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from agent_project.gui.chat_list import ChatListPanel

_TITLE_LENGTH = 200
_SETTLE = 4
_WIDTH = 280
_HEIGHT = 400


def _settle() -> None:
    for _ in range(_SETTLE):
        QApplication.processEvents()


def test_long_title_gives_no_horizontal_scrollbar(qapp) -> None:
    panel = ChatListPanel()
    panel.resize(_WIDTH, _HEIGHT)
    panel.show()
    title = "very long title " * (_TITLE_LENGTH // 16)
    panel.set_chats(
        [{"id": "a", "title": title, "updated_at": "2026-12-08T10:00:00"}], "a"
    )
    _settle()
    view = panel._list
    assert view.horizontalScrollBar().maximum() == 0
    chats = [
        view.item(row)
        for row in range(view.count())
        if view.item(row).data(Qt.ItemDataRole.UserRole)
    ]
    assert chats
    assert all(item.sizeHint().width() <= view.viewport().width() for item in chats)
    assert chats[0].toolTip() == title
    panel.close()


def test_items_follow_the_viewport_width(qapp) -> None:
    panel = ChatListPanel()
    panel.resize(_WIDTH, _HEIGHT)
    panel.show()
    panel.set_chats([{"id": "a", "title": "x" * _TITLE_LENGTH}], "a")
    _settle()
    panel.resize(_WIDTH // 2, _HEIGHT)
    _settle()
    view = panel._list
    widths = [
        view.item(row).sizeHint().width()
        for row in range(view.count())
        if view.item(row).data(Qt.ItemDataRole.UserRole)
    ]
    assert widths
    assert all(width <= view.viewport().width() for width in widths)
    panel.close()
