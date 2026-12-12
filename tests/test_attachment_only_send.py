"""A message that is only attachments sends; a fully empty one does not."""

from __future__ import annotations

import json
import time

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from agent_project import chat_controller
from agent_project.chat_export import export_json, export_markdown
from agent_project.consts import EXPORT_YOU_HEADING
from agent_project.gui.chat_view import ChatBubble
from agent_project.llm import MockClient

WAIT_S = 5.0
POLL_MS = 10
FILE = "/data/clip.mp4"


def _wait_idle(window) -> None:
    """Wait for the run and for the window to store its turn."""
    deadline = time.monotonic() + WAIT_S
    while time.monotonic() < deadline:
        if not window._chat.busy and window._chat.session.get("turns"):
            return
        QTest.qWait(POLL_MS)
    raise AssertionError("timed out")


def _outgoing(window) -> list[ChatBubble]:
    return [
        bubble
        for bubble in window.findChildren(ChatBubble)
        if bubble.objectName() == "bubble-out"
    ]


@pytest.fixture
def window(make_window):
    built = make_window()
    built._chat._client = MockClient([{"text": "seen"}])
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


@pytest.mark.parametrize("typed", ["", "   \n "])
def test_attachment_with_blank_text_sends_from_button_and_stores_the_turn(
    window, runs, typed
) -> None:
    window._pending = [FILE]
    window._prompt.setText(typed)
    window._composer.send_button.click()
    _wait_idle(window)
    assert len(runs) == 1
    turn = window._chat.session["turns"][0]
    assert turn["goal"] == ""
    assert [item["virtual"] for item in turn["attachments"]] == [FILE]
    assert _outgoing(window) == []


def test_enter_sends_an_attachment_with_empty_text(window, runs) -> None:
    window._pending = [FILE]
    QTest.keyClick(window._prompt, Qt.Key.Key_Return)
    _wait_idle(window)
    assert len(runs) == 1
    assert window._chat.session["turns"][0]["goal"] == ""


def test_replay_of_the_stored_turn_shows_no_text_bubble(window) -> None:
    window._pending = [FILE]
    window._send()
    _wait_idle(window)
    window._log.replay(
        window._chat.session["turns"], window._chat.session["messages"]
    )
    assert _outgoing(window) == []


def test_nothing_to_send_starts_no_run(window, runs) -> None:
    window._prompt.setText("  ")
    window._composer.send_button.click()
    QTest.keyClick(window._prompt, Qt.Key.Key_Return)
    assert runs == []
    assert not window._chat.busy
    assert window._chat.session["turns"] == []


def test_exports_of_an_attachment_only_turn_have_no_blank_user_body() -> None:
    session = {
        "title": "Files",
        "turns": [{"goal": "", "answer": "seen", "attachments": [FILE]}],
    }
    markdown = export_markdown(session)
    heading = f"## {EXPORT_YOU_HEADING}\n\n"
    assert markdown.count(heading) == 1
    assert f"{heading}\n" not in markdown
    assert f"`{FILE}`" in markdown
    turn = json.loads(export_json(session))["turns"][0]
    assert "goal" not in turn
    assert turn["attachments"] == [FILE]
