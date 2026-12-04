"""Offscreen smoke test: the GUI window runs a turn through the controller."""

import os
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from agent_project.consts import AGENTIC_HOME_ENV  # noqa: E402
from agent_project.gui.app import AgenticWindow  # noqa: E402
from agent_project.gui.chat_view import ChatBubble  # noqa: E402
from agent_project.llm import MockClient  # noqa: E402

_WAIT_S = 5.0


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def _wait_for(qapp, condition) -> None:
    deadline = time.monotonic() + _WAIT_S
    while time.monotonic() < deadline:
        qapp.processEvents()
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("timed out")


def test_window_runs_turn_and_shows_bubbles(qapp, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv(AGENTIC_HOME_ENV, str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path)
    window = AgenticWindow()
    window._chat._client = MockClient([{"text": "Hello **there**"}])
    window._prompt.setText("hi")
    window._send()
    _wait_for(qapp, lambda: len(window.findChildren(ChatBubble)) == 2)
    kinds = [bubble.objectName() for bubble in window.findChildren(ChatBubble)]
    assert sorted(kinds) == ["bubble-in", "bubble-out"]
    assert window._chat.busy is False
    assert window._chat.session["turns"][0]["answer"] == "Hello **there**"
    window.close()


def test_window_shows_error_without_crashing(qapp, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv(AGENTIC_HOME_ENV, str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path)
    shown: list[str] = []
    window = AgenticWindow()
    window._error.disconnect()
    window._error.connect(shown.append)
    window._chat._client = MockClient([])
    window._prompt.setText("hi")
    window._send()
    _wait_for(qapp, lambda: bool(shown))
    assert window._chat.busy is False
    window.close()
