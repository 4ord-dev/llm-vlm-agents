"""One Enter is one user bubble and one run; empty replies and a busy Enter explain."""

from __future__ import annotations

import time

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel

from agent_project import chat_controller
from agent_project.consts import GUI_BUSY_HINT, GUI_EMPTY_REPLY
from agent_project.gui.chat_view import ChatBubble
from agent_project.gui.error_bubble import ErrorBubble
from agent_project.llm import MockClient

WAIT_S = 5.0
POLL_MS = 10


def _wait_for(condition) -> None:
    deadline = time.monotonic() + WAIT_S
    while time.monotonic() < deadline:
        if condition():
            return
        QTest.qWait(POLL_MS)
    raise AssertionError("timed out")


def _bubbles(window, kind: str) -> list[ChatBubble]:
    return [b for b in window.findChildren(ChatBubble) if b.objectName() == kind]


@pytest.fixture
def window(make_window):
    built = make_window()
    built._chat._client = MockClient([])
    return built


@pytest.fixture
def runs(monkeypatch) -> list[object]:
    calls: list[object] = []
    real = chat_controller.run_agent

    def counted(*args, **kwargs):
        calls.append(args)
        return real(*args, **kwargs)

    monkeypatch.setattr(chat_controller, "run_agent", counted)
    return calls


def _user_messages(window) -> list[dict]:
    return [m for m in window._chat.messages if m.get("role") == "user"]


def test_two_messages_get_two_answers_and_two_saved_turns(window) -> None:
    window._chat._client = MockClient([{"text": "one"}, {"text": "two"}])
    for text, bubbles in (("test", 1), ("test test", 2)):
        window._prompt.setText(text)
        window._send()
        _wait_for(lambda n=bubbles: len(_bubbles(window, "bubble-in")) == n)
        _wait_for(lambda: not window._chat.busy)
    assert len(_bubbles(window, "bubble-out")) == 2
    assert [t["goal"] for t in window._chat.session["turns"]] == ["test", "test test"]


def test_an_empty_reply_is_a_retryable_error_and_a_stored_turn(window) -> None:
    window._chat._client = MockClient([{"text": ""}])
    window._prompt.setText("test")
    window._send()
    _wait_for(lambda: bool(window.findChildren(ErrorBubble)))
    texts = [
        label.text()
        for label in window.findChildren(ErrorBubble)[0].findChildren(QLabel)
    ]
    assert GUI_EMPTY_REPLY in texts
    assert len(window._chat.session["turns"]) == 1
    assert not _bubbles(window, "bubble-in")


def test_enter_while_busy_explains_instead_of_staying_silent(
    window, monkeypatch
) -> None:
    shown: list[str] = []
    monkeypatch.setattr(window._toast, "show_message", shown.append)
    window._chat._busy = True
    window._prompt.setText("second")
    window._send()
    assert shown == [GUI_BUSY_HINT]
    assert window._prompt.text() == "second"
    window._prompt.setText("")
    window._send()
    assert shown == [GUI_BUSY_HINT]


@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Enter])
def test_one_enter_is_one_bubble_one_message_one_run(window, runs, key) -> None:
    window._chat._client = MockClient([{"text": "answer"}])
    QTest.keyClicks(window._prompt, "test")
    QTest.keyClick(window._prompt, key)
    QTest.keyClick(window._prompt, key)
    _wait_for(lambda: len(_bubbles(window, "bubble-in")) == 1)
    assert len(_bubbles(window, "bubble-out")) == 1
    assert len(_user_messages(window)) == 1
    assert len(runs) == 1


def test_enter_then_the_send_button_does_not_send_twice(window, runs) -> None:
    window._chat._client = MockClient([{"text": "answer"}])
    window._prompt.setText("test")
    QTest.keyClick(window._prompt, Qt.Key.Key_Return)
    window._composer.send_button.click()
    _wait_for(lambda: not window._chat.busy)
    assert len(_bubbles(window, "bubble-out")) == 1
    assert len(_user_messages(window)) == 1
    assert len(runs) == 1


def test_an_attachment_only_send_has_no_user_bubble(window) -> None:
    from agent_project.consts import ATTACH_ONLY_HINT

    window._chat._client = MockClient([{"text": "seen"}])
    window._pending = ["/data/clip.mp4"]
    window._send()
    _wait_for(lambda: not window._chat.busy)
    assert _bubbles(window, "bubble-out") == []
    body = _user_messages(window)[0]["content"]
    text = body[0]["text"] if isinstance(body, list) else body
    assert ATTACH_ONLY_HINT in text
    assert "Look at the attached files." not in text


def test_the_button_alone_sends_once(window, runs) -> None:
    window._chat._client = MockClient([{"text": "answer"}])
    window._prompt.setText("test")
    window._composer.send_button.click()
    _wait_for(lambda: len(_bubbles(window, "bubble-in")) == 1)
    assert len(_bubbles(window, "bubble-out")) == 1
    assert len(runs) == 1
