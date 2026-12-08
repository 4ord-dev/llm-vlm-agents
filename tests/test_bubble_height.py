"""Agent bubbles never stretch taller than their text, whatever the resizing."""

from __future__ import annotations

from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import QApplication

from agent_project.consts import SECTION_CHATS, SECTION_NONE
from agent_project.gui.chat_view import ChatBubble, MarkdownBody

_SLACK_PX = 4
_TITLE_GAP_PX = 8
_REPLIES = (
    "Коротка відповідь.",
    "Довга відповідь. " * 80,
    "- один\n- два\n- три\n- чотири",
    "```python\nprint('hi')\nfor i in range(3):\n    print(i)\n```",
    "| a | b |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |",
    "https://example.com/" + "very-long-path-segment/" * 12,
)
_WIDTHS = (700, 1600, 900)


def _needed_height(body: MarkdownBody) -> int:
    document = QTextDocument()
    document.setDefaultFont(body.font())
    document.setMarkdown(body.text())
    document.setTextWidth(body.width())
    return int(document.size().height())


def _check(window) -> None:
    QApplication.processEvents()
    for bubble in window._log.findChildren(ChatBubble):
        body = bubble.findChild(MarkdownBody)
        title = bubble.findChild(type(bubble.layout().itemAt(0).widget()))
        assert body.height() <= _needed_height(body) + _SLACK_PX
        gap = body.geometry().top() - title.geometry().bottom()
        assert gap <= _TITLE_GAP_PX


def test_bubbles_stay_text_height_through_resizes_and_dock(make_window) -> None:
    window = make_window()
    window._rail.select_section(SECTION_NONE)
    for reply in _REPLIES:
        window._log.add_agent(reply)
    window.show()
    _check(window)
    for width in _WIDTHS:
        window.resize(width, 800)
        _check(window)
    window._rail.select_section(SECTION_CHATS)
    _check(window)
    window._rail.select_section(SECTION_NONE)
    _check(window)
