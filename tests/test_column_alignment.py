"""Reply edges line up with the composer's visible glass, scrollbar or not."""

from __future__ import annotations

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication

from agent_project.consts import SECTION_CHATS, SECTION_NONE
from agent_project.gui.chat_view import ChatBubble

_TOLERANCE_PX = 1
_WIDTHS = (700, 900, 1400)
_MANY = 30


def _edges(window) -> tuple[int, int, int, int]:
    """Glass left/right, then the agent bubble's left and user bubble's right."""
    QApplication.processEvents()
    glass = window._composer.glass_rect()
    left = window._composer.mapTo(window, QPoint(round(glass.left()), 0)).x()
    right = window._composer.mapTo(window, QPoint(round(glass.right()), 0)).x()
    agent = [
        b for b in window._log.findChildren(ChatBubble) if b.objectName() == "bubble-in"
    ]
    user = [
        b
        for b in window._log.findChildren(ChatBubble)
        if b.objectName() == "bubble-out"
    ]
    agent_left = agent[0].mapTo(window, QPoint(0, 0)).x()
    user_right = user[0].mapTo(window, QPoint(user[0].width(), 0)).x()
    return left, right, agent_left, user_right


def _check(window) -> None:
    left, right, agent_left, user_right = _edges(window)
    assert abs(agent_left - left) <= _TOLERANCE_PX
    assert abs(user_right - right) <= _TOLERANCE_PX


def _fill(window, count: int) -> None:
    for index in range(count):
        window._log.add_user("question " * 60)
        window._log.add_agent(f"answer {index} " * 80)


def test_edges_match_at_every_width_panel_and_scrollbar_state(make_window) -> None:
    for count, scrollbar in ((1, False), (_MANY, True)):
        window = make_window()
        _fill(window, count)
        window.show()
        for section in (SECTION_NONE, SECTION_CHATS):
            window._rail.select_section(section)
            for width in _WIDTHS:
                window.resize(width, 800)
                QApplication.processEvents()
                shown = window._log.verticalScrollBar().isVisible()
                assert shown == scrollbar
                _check(window)
