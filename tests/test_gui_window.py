"""Offscreen GUI tests: turns, citations, stop, chats, errors, multi-line input."""

import json
import os
import threading
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QInputDialog,
    QMessageBox,
    QPushButton,
)

from agent_project.consts import (  # noqa: E402
    AGENTIC_HOME_ENV,
    GUI_PROVIDER_LABELS,
    TOOL_READ_FILE,
)
from agent_project.gui import app as gui_app  # noqa: E402
from agent_project.gui.app import AgenticWindow  # noqa: E402
from agent_project.gui.chat_view import ChatBubble  # noqa: E402
from agent_project.gui.error_bubble import ErrorBubble  # noqa: E402
from agent_project.llm import MockClient  # noqa: E402
from agent_project.paths import data_host  # noqa: E402
from agent_project.session import empty_session, list_chats, save_chat  # noqa: E402

_WAIT_S = 5.0


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def make_window(qapp, tmp_path: Path, monkeypatch):
    monkeypatch.setenv(AGENTIC_HOME_ENV, str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path)
    windows: list[AgenticWindow] = []

    def build(replies: list[dict] | None = None) -> AgenticWindow:
        window = AgenticWindow()
        if replies is not None:
            window._chat._client = MockClient(replies)
        windows.append(window)
        return window

    yield build
    for window in windows:
        window.close()


def _wait_for(qapp, condition) -> None:
    deadline = time.monotonic() + _WAIT_S
    while time.monotonic() < deadline:
        qapp.processEvents()
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("timed out")


def _bubbles(window: AgenticWindow, kind: str) -> list[ChatBubble]:
    return [b for b in window.findChildren(ChatBubble) if b.objectName() == kind]


def _read_call(path: str) -> dict:
    arguments = json.dumps({"path": path})
    return {"id": "1", "name": TOOL_READ_FILE, "arguments": arguments}


def test_window_runs_turn_and_shows_bubbles(qapp, make_window) -> None:
    window = make_window([{"text": "Hello **there**"}])
    window._prompt.setText("hi")
    window._send()
    _wait_for(qapp, lambda: len(window.findChildren(ChatBubble)) == 2)
    assert len(_bubbles(window, "bubble-out")) == 1
    assert len(_bubbles(window, "bubble-in")) == 1
    assert window._chat.busy is False
    assert window._chat.session["turns"][0]["answer"] == "Hello **there**"


def test_activity_and_citations(qapp, make_window, tmp_path: Path, monkeypatch) -> None:
    window = make_window(
        [
            {"text": "", "tool_calls": [_read_call("/data/a.md")]},
            {"text": "It says hi."},
        ]
    )
    (data_host(tmp_path / "home") / "a.md").write_text("hi", encoding="utf-8")
    previews: list[str] = []
    monkeypatch.setattr(
        gui_app.PreviewDialog, "exec", lambda self: previews.append(self.windowTitle())
    )
    window._prompt.setText("read a.md")
    window._send()
    _wait_for(qapp, lambda: len(_bubbles(window, "bubble-in")) == 1)
    cites = [b for b in window.findChildren(QPushButton) if b.objectName() == "cite"]
    assert [c.text() for c in cites] == ["/data/a.md"]
    cites[0].click()
    assert previews == ["/data/a.md"]
    panel = window._log.findChildren(gui_app.ActivityPanel)[0]
    assert any("read_file" in row and "/data/a.md" in row for row in panel.row_texts())
    assert panel.rows_visible() is False
    saved = window._chat.session["turns"][0]
    assert saved["cited"] == ["/data/a.md"]


def test_citations_replay_from_saved_chat(qapp, make_window) -> None:
    window = make_window()
    chat = empty_session()
    chat["turns"] = [{"goal": "g", "answer": "a", "cited": ["/data/x.md"]}]
    chat["messages"] = [{"role": "user", "content": "g"}]
    window._log.replay(chat["turns"], chat["messages"])
    cites = [b for b in window.findChildren(QPushButton) if b.objectName() == "cite"]
    assert [c.text() for c in cites] == ["/data/x.md"]


class _BlockingClient:
    def __init__(self) -> None:
        self.started = threading.Event()
        self.release = threading.Event()

    def complete(self, messages, tools=None) -> dict:
        self.started.set()
        self.release.wait(_WAIT_S)
        return {"text": "", "tool_calls": [_read_call("/data/a.md")]}


def test_stop_cancels_run_and_reenables_composer(qapp, make_window) -> None:
    window = make_window()
    client = _BlockingClient()
    window._chat._client = client
    window._prompt.setText("go")
    window._send()
    assert window._send_button.accessibleName() == "Stop"
    assert window._prompt.isEnabled() is False
    _wait_for(qapp, client.started.is_set)
    window._stop()
    client.release.set()
    _wait_for(qapp, lambda: len(_bubbles(window, "bubble-in")) == 1)
    assert "cancelled" in window._chat.session["turns"][0]["answer"]
    assert window._send_button.accessibleName() == "Send"
    assert window._prompt.isEnabled() is True


def test_rename_and_delete_chat(qapp, make_window, monkeypatch) -> None:
    window = make_window()
    root = window._chat.chats_root
    for goal in ("first", "second"):
        chat = empty_session()
        chat["turns"] = [{"goal": goal, "answer": "ok"}]
        save_chat(chat, root)
    window._reload_chats()
    assert len(window._chat_list.chat_ids()) == 2
    first_id = window._chat_list.chat_ids()[0]
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Renamed", True))
    window._rename_chat(first_id)
    assert "Renamed" in [c["title"] for c in list_chats(root)]
    monkeypatch.setattr(
        QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes
    )
    window._delete_chat(window._chat_list.chat_ids()[0])
    assert len(list_chats(root)) == 1
    assert len(window._chat_list.chat_ids()) == 1


def test_empty_chat_is_not_saved(qapp, make_window) -> None:
    window = make_window()
    window._new_chat()
    window._new_chat()
    assert list_chats(window._chat.chats_root) == []


def test_error_bubble_with_retry(qapp, make_window) -> None:
    window = make_window([])
    window._prompt.setText("hi")
    window._send()
    _wait_for(qapp, lambda: bool(window.findChildren(ErrorBubble)))
    bubble = window.findChildren(ErrorBubble)[0]
    labels = [b.text() for b in bubble.findChildren(QPushButton)]
    assert labels == ["Retry"]
    window._chat._client = MockClient([{"text": "ok now"}])
    window._retry()
    _wait_for(qapp, lambda: len(_bubbles(window, "bubble-in")) == 1)
    assert len(_bubbles(window, "bubble-out")) == 1
    assert window._chat.messages[-1]["content"] == "ok now"


def test_connection_problem_offers_settings(qapp, make_window) -> None:
    window = make_window()
    window._prompt.setText("hi")
    window._send()
    _wait_for(qapp, lambda: bool(window.findChildren(ErrorBubble)))
    bubble = window.findChildren(ErrorBubble)[0]
    labels = [b.text() for b in bubble.findChildren(QPushButton)]
    assert labels == ["Retry", "Open Settings"]


def test_shift_enter_adds_line_and_enter_sends(qapp, make_window) -> None:
    window = make_window([{"text": "got it"}])
    composer = window._prompt
    QTest.keyClicks(composer, "one")
    QTest.keyClick(composer, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
    QTest.keyClicks(composer, "two")
    assert composer.text() == "one\ntwo"
    QTest.keyClick(composer, Qt.Key.Key_Return)
    _wait_for(qapp, lambda: len(_bubbles(window, "bubble-in")) == 1)
    assert window._active_goal == "one\ntwo"


def test_model_pill_shows_provider_and_model(qapp, make_window) -> None:
    window = make_window()
    provider, model = window._chat.model_label
    text = window._topbar.model_pill.text()
    assert model in text
    assert GUI_PROVIDER_LABELS[provider] in text
