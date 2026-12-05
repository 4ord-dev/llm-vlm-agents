"""Transcript behaviour: follow the bottom, bubbles never scroll inside."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QScrollBar  # noqa: E402

from agent_project.gui.chat_view import ChatTranscript  # noqa: E402

_TOLERANCE_PX = 2
_LONG = "A long line of words that wraps around the bubble. " * 8


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def _settle(qapp, rounds: int = 4) -> None:
    for _ in range(rounds):
        qapp.processEvents()


@pytest.fixture
def transcript(qapp):
    view = ChatTranscript()
    view.resize(800, 400)
    view.show()
    _settle(qapp)
    yield view
    view.close()


def _gap(view: ChatTranscript) -> int:
    bar = view.verticalScrollBar()
    return bar.maximum() - bar.value()


def _turn(view: ChatTranscript, qapp, index: int) -> None:
    view.add_user(f"question {index}\n\n{_LONG}")
    _settle(qapp)
    assert _gap(view) <= _TOLERANCE_PX
    panel = view.add_activity()
    _settle(qapp)
    assert _gap(view) <= _TOLERANCE_PX
    panel.add_calls(["read_file"])
    _settle(qapp)
    assert _gap(view) <= _TOLERANCE_PX
    panel.finish_call("read_file", {"path": "/data/a.md"}, '{"status":"ok"}')
    panel.finish(2, 1.0)
    _settle(qapp)
    assert _gap(view) <= _TOLERANCE_PX
    view.add_agent(f"answer {index}\n\n- one\n- two\n\n{_LONG}")
    _settle(qapp)
    assert _gap(view) <= _TOLERANCE_PX


def test_follows_bottom_through_twelve_turns(qapp, transcript) -> None:
    for index in range(12):
        _turn(transcript, qapp, index)


def test_growing_and_collapsing_activity_keeps_bottom(qapp, transcript) -> None:
    for index in range(4):
        transcript.add_agent(f"filler {index}\n\n{_LONG}")
    panel = transcript.add_activity()
    _settle(qapp)
    panel.add_calls([f"tool_{n}" for n in range(5)])
    _settle(qapp)
    assert _gap(transcript) <= _TOLERANCE_PX
    panel.finish(5, 2.0)
    _settle(qapp)
    assert _gap(transcript) <= _TOLERANCE_PX


def test_scrolling_up_stops_following_until_next_send(qapp, transcript) -> None:
    for index in range(6):
        transcript.add_agent(f"message {index}\n\n{_LONG}")
    _settle(qapp)
    bar = transcript.verticalScrollBar()
    for _ in range(3):
        bar.triggerAction(QScrollBar.SliderAction.SliderPageStepSub)
    _settle(qapp)
    held = bar.value()
    assert bar.maximum() - held > _TOLERANCE_PX

    transcript.add_agent(f"late reply\n\n{_LONG}")
    _settle(qapp)
    assert bar.value() == held

    transcript.add_user("new question")
    _settle(qapp)
    assert _gap(transcript) <= _TOLERANCE_PX


def test_replay_ends_at_bottom(qapp, transcript) -> None:
    turns = [
        {"goal": f"goal {n}", "answer": f"answer {n}\n\n{_LONG}"} for n in range(30)
    ]
    transcript.replay(turns, [])
    _settle(qapp)
    assert _gap(transcript) <= _TOLERANCE_PX


def test_resize_while_following_stays_at_bottom(qapp, transcript) -> None:
    for index in range(8):
        transcript.add_agent(f"message {index}\n\n{_LONG}")
    _settle(qapp)
    transcript.resize(500, 300)
    _settle(qapp)
    assert _gap(transcript) <= _TOLERANCE_PX
    transcript.resize(1100, 500)
    _settle(qapp)
    assert _gap(transcript) <= _TOLERANCE_PX
