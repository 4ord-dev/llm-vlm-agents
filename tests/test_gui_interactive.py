"""Interactive widgets are painted natively, never shown as SVG text."""

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QWheelEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QLabel,
    QPlainTextEdit,
    QTextEdit,
)

from agent_project.gui import interactive_view  # noqa: E402
from agent_project.gui.chat_view import ChatTranscript  # noqa: E402
from agent_project.gui.interactive_view import InteractiveMessage  # noqa: E402

_WAIT_S = 8.0
_TICKS = 20
_TICK_PAUSE_S = 0.03
_TOLERANCE_PX = 2

CODE = """
from textual.widget import Widget
from textual.widgets import Button, Static

class Interactive(Widget):
    count = 0

    def compose(self):
        yield Static("count: 0", id="count")
        yield Button("Increment", id="inc")

    def on_button_pressed(self, event):
        if event.button.id == "inc":
            self.count = self.count + 1
            self.query_one("#count", Static).update(f"count: {self.count}")
"""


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


def _row_texts(canvas) -> list[str]:
    return ["".join(run[0] for run in row) for row in canvas.frame]


def _find(canvas, needle: str) -> tuple[int, int]:
    for row, text in enumerate(_row_texts(canvas)):
        col = text.find(needle)
        if col >= 0:
            return col, row
    raise AssertionError(f"{needle!r} not on screen")


@pytest.fixture
def message(qapp):
    widget = InteractiveMessage("Counter", CODE)
    widget.resize(900, 600)
    widget.show()
    _wait_for(qapp, lambda: widget.surface.canvas.has_frame())
    yield widget
    widget.shutdown()
    widget.close()


def test_no_text_box_shows_frame_markup(qapp, message) -> None:
    boxes = message.findChildren(QPlainTextEdit) + message.findChildren(QTextEdit)
    visible = [box for box in boxes if box.isVisibleTo(message)]
    assert visible == []
    for label in message.findChildren(QLabel):
        assert "<svg" not in label.text()
    for box in message.findChildren(QPlainTextEdit):
        assert "rich-terminal" not in box.toPlainText()
    assert any("count: 0" in text for text in _row_texts(message.surface.canvas))


def test_canvas_paints_colours_and_keeps_its_size(qapp, message) -> None:
    canvas = message.surface.canvas
    image = canvas.grab().toImage()
    colours = {
        image.pixel(x, y)
        for x in range(0, image.width(), 3)
        for y in range(0, image.height(), 3)
    }
    assert len(colours) >= 2
    sizes = set()
    for _ in range(_TICKS):
        qapp.processEvents()
        time.sleep(_TICK_PAUSE_S)
        sizes.add((canvas.size().width(), canvas.size().height(), message.height()))
    assert len(sizes) == 1


def test_click_on_the_button_cell_increments(qapp, message) -> None:
    canvas = message.surface.canvas
    col, row = _find(canvas, "Increment")
    width, height = canvas.cell_size
    point = QPoint(int((col + 2) * width), int((row + 0.5) * height))
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=point)
    _wait_for(qapp, lambda: any("count: 1" in t for t in _row_texts(canvas)))


def test_wheel_is_not_swallowed_and_does_not_resize(qapp, message) -> None:
    height = message.height()
    point = QPointF(20, 20)
    event = QWheelEvent(
        point,
        point,
        QPoint(0, 0),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(message.surface, event)
    QApplication.sendEvent(message.surface.canvas, event)
    assert not event.isAccepted()
    qapp.processEvents()
    assert message.height() == height


def test_transcript_does_not_move_while_idle(qapp) -> None:
    view = ChatTranscript()
    view.resize(800, 400)
    view.show()
    for index in range(6):
        view.add_agent(f"message {index}\n\n" + "words " * 60)
    view.add_interactive("Counter", CODE)
    canvas = view.findChildren(InteractiveMessage)[0].surface.canvas
    _wait_for(qapp, canvas.has_frame)
    bar = view.verticalScrollBar()
    bar.setValue(bar.maximum() // 2)
    held = bar.value()
    for _ in range(_TICKS):
        qapp.processEvents()
        time.sleep(_TICK_PAUSE_S)
        assert abs(bar.value() - held) <= _TOLERANCE_PX
    for box in view.findChildren(InteractiveMessage):
        box.shutdown()
    view.close()


def test_shutdown_joins_the_thread(qapp) -> None:
    widget = InteractiveMessage("Counter", CODE)
    widget.show()
    _wait_for(qapp, lambda: widget.surface.canvas.has_frame())
    thread = widget.surface.thread
    assert thread is not None and thread.is_alive()
    widget.shutdown()
    assert not thread.is_alive()
    widget.close()


def test_render_failure_is_a_one_line_message(qapp, monkeypatch) -> None:
    def broken(_app):
        raise RuntimeError("compositor moved")

    monkeypatch.setattr(interactive_view, "frame_strips", broken)
    widget = InteractiveMessage("Counter", CODE)
    widget.show()
    _wait_for(qapp, lambda: widget.surface.canvas.message != "")
    assert widget.surface.canvas.message.startswith("Widget failed:")
    assert "<svg" not in widget.surface.canvas.message
    widget.shutdown()
    widget.close()
