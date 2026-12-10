"""Transcript behaviour: follow the bottom, bubbles never scroll inside."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QWheelEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QScrollBar, QWidget  # noqa: E402

from agent_project.gui.chat_view import (  # noqa: E402
    ChatBubble,
    ChatTranscript,
    MarkdownBody,
)

_TOLERANCE_PX = 2
_LONG = "A long line of words that wraps around the bubble. " * 8


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def _settle(qapp, rounds: int = 4) -> None:
    for _ in range(rounds):
        qapp.processEvents()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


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


REPLIES = {
    "bullets": "Attached photo:\n\n- printer on the desk\n- cable under it\n- no label",
    "paragraph": _LONG,
    "nested": "- a\n  - b\n    - c\n- d\n\nEnd line",
    "code": "Run this:\n\n```\nprint('hello world')\nprint('again')\n```\n\nDone.",
    "table": "| a | b |\n| - | - |\n| 1 | 2 |\n| 3 | 4 |\n\nTable end",
    "url": "See https://example.com/" + "x" * 100 + " for more.",
}


def _bodies(view: ChatTranscript) -> list[MarkdownBody]:
    return view.findChildren(MarkdownBody)


@pytest.mark.parametrize("width", [500, 800, 1200])
@pytest.mark.parametrize("name", sorted(REPLIES))
def test_bubble_body_is_a_label_and_nothing_is_clipped(
    qapp, transcript, name, width
) -> None:
    transcript.resize(width, 600)
    transcript.add_agent(REPLIES[name])
    _settle(qapp)
    body = _bodies(transcript)[0]
    assert isinstance(body, QLabel)
    assert body.heightForWidth(body.width()) <= body.height()


def _wheel_up() -> QWheelEvent:
    point = QPointF(10, 10)
    return QWheelEvent(
        point,
        point,
        QPoint(0, 0),
        QPoint(0, 120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )


def _deliver_wheel(widget: QWidget) -> QWidget | None:
    """Bubble up like Qt does: the first widget that accepts the wheel wins."""
    target: QWidget | None = widget
    while target is not None:
        event = _wheel_up()
        QApplication.sendEvent(target, event)
        if event.isAccepted():
            return target
        target = target.parentWidget()
    return None


def test_wheel_over_a_bubble_scrolls_the_transcript(qapp, transcript) -> None:
    for index in range(8):
        transcript.add_agent(f"message {index}\n\n- one\n- two\n\n{_LONG}")
    _settle(qapp)
    bar = transcript.verticalScrollBar()
    before = bar.value()
    body = _bodies(transcript)[-1]
    event = _wheel_up()
    QApplication.sendEvent(body, event)
    assert not event.isAccepted()
    assert _deliver_wheel(body) is transcript.viewport()
    _settle(qapp)
    assert bar.value() < before


def test_bubble_text_reaches_the_bottom_edge(qapp, transcript) -> None:
    transcript.add_agent(REPLIES["bullets"])
    _settle(qapp)
    body = _bodies(transcript)[0]
    image = body.grab().toImage()
    background = image.pixelColor(0, image.height() - 1)
    last = max(
        y
        for y in range(image.height())
        for x in range(0, image.width(), 2)
        if image.pixelColor(x, y) != background
    )
    assert last >= image.height() * 0.6


def test_replay_builds_the_same_bodies(qapp, transcript) -> None:
    transcript.add_user("hi")
    transcript.add_agent(REPLIES["bullets"])
    _settle(qapp)
    live = [body.text() for body in _bodies(transcript)]
    transcript.replay(
        [{"goal": "hi", "answer": REPLIES["bullets"]}],
        [],
    )
    _settle(qapp)
    assert [body.text() for body in _bodies(transcript)] == live


def test_replaying_files_only_skips_the_empty_bubble(qapp, transcript) -> None:
    transcript.replay(
        [{"goal": "", "answer": "ok", "attachments": ["/data/a.mp4"]}],
        [],
    )
    _settle(qapp)
    outgoing = [
        bubble
        for bubble in transcript.findChildren(ChatBubble)
        if bubble.objectName() == "bubble-out"
    ]
    assert outgoing == []


def test_replay_from_messages_shows_the_owner_text_not_the_wrapper(
    qapp, transcript, tmp_path
) -> None:
    from agent_project.agent import _goal_text
    from agent_project.mounts import Mount, Store

    wrapped = _goal_text("test", Store([Mount("/data", tmp_path)]), [], True)
    transcript.replay([], [{"role": "user", "content": wrapped}])
    _settle(qapp)
    texts = [label.text() for label in transcript.findChildren(QLabel)]
    assert any(text == "test" for text in texts) or any(
        "test" in body.toPlainText() for body in transcript.findChildren(MarkdownBody)
    )
    assert not any("Mounted stores" in text for text in texts)


def _wheel(view, angle: int = 0, pixel: int = 0) -> None:
    event = QWheelEvent(
        QPointF(10, 10),
        view.mapToGlobal(QPointF(10, 10)),
        QPoint(0, pixel),
        QPoint(0, angle),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(view.viewport(), event)


def _tall(transcript, qapp) -> None:
    for _ in range(40):
        transcript.add_user("line " * 20)
    _settle(qapp, 12)


def test_a_wheel_notch_glides_to_its_target(transcript, qapp) -> None:
    from PySide6.QtTest import QTest

    from agent_project.consts import GUI_WHEEL_SCROLL_MS
    from agent_project.gui import motion

    _tall(transcript, qapp)
    bar = transcript.verticalScrollBar()
    bar.setValue(bar.maximum() // 2)
    transcript._user_scrolled(0)
    start = bar.value()
    seen: list[int] = []
    bar.valueChanged.connect(seen.append)
    motion.set_enabled(True)
    _wheel(transcript, angle=-120)
    QTest.qWait(GUI_WHEEL_SCROLL_MS * 3)
    end = bar.value()
    assert end > start
    assert any(start < value < end for value in seen)


def test_a_trackpad_delta_scrolls_at_once(transcript, qapp) -> None:
    _tall(transcript, qapp)
    bar = transcript.verticalScrollBar()
    bar.setValue(bar.maximum() // 2)
    start = bar.value()
    _wheel(transcript, angle=-120, pixel=-30)
    assert bar.value() > start
