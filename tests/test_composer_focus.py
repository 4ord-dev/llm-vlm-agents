"""The whole composer block hovers, focuses and takes a click, not just the input."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

HALF = 2


def _ready(make_window):
    window = make_window()
    window.resize(1180, 800)
    window.show()
    QApplication.processEvents()
    return window


def _click(widget, point: QPoint) -> None:
    for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
        event = QMouseEvent(
            kind,
            point,
            widget.mapToGlobal(point),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        QApplication.sendEvent(widget, event)
    QApplication.processEvents()


def test_the_input_has_no_frame_or_hover_of_its_own(make_window) -> None:
    window = _ready(make_window)
    prompt = window._prompt
    assert not prompt.testAttribute(Qt.WidgetAttribute.WA_Hover)
    assert not prompt.testAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect)


def test_a_click_on_the_margin_focuses_the_input_with_the_caret_at_the_end(
    make_window,
) -> None:
    window = _ready(make_window)
    panel, prompt = window._composer, window._prompt
    prompt.setPlainText("hello there")
    prompt.moveCursor(prompt.textCursor().MoveOperation.Start)
    window.setFocus()
    QApplication.processEvents()
    assert not prompt.hasFocus()
    _click(panel, QPoint(panel.glass_rect().toRect().left() + HALF, HALF * 4))
    assert prompt.hasFocus()
    assert prompt.textCursor().position() == len("hello there")


def test_a_click_on_the_chips_strip_focuses_the_input(make_window) -> None:
    window = _ready(make_window)
    panel = window._composer
    window.setFocus()
    chips = panel.chips
    chips.show()
    _click(chips, QPoint(HALF, HALF))
    assert panel.prompt.hasFocus()


def test_a_click_in_the_gap_between_rows_focuses_the_input(make_window) -> None:
    window = _ready(make_window)
    panel = window._composer
    window.setFocus()
    gap = QPoint(panel.width() // 2, panel.chips.geometry().bottom() + 1)
    _click(panel, gap)
    assert panel.prompt.hasFocus()


def test_the_ring_follows_the_whole_block(make_window) -> None:
    window = _ready(make_window)
    panel = window._composer
    panel.prompt.clearFocus()
    QApplication.processEvents()
    quiet = panel.grab().toImage()
    panel.prompt.setFocus()
    QApplication.processEvents()
    assert panel.focus_ring_level() == 1.0
    ringed = panel.grab().toImage()
    edge = panel.glass_rect().toRect()
    probe = (edge.center().x(), edge.top())
    assert ringed.pixelColor(*probe) != quiet.pixelColor(*probe)


def test_clicking_the_mic_does_not_take_focus_from_the_input(make_window) -> None:
    window = _ready(make_window)
    panel = window._composer
    panel.prompt.setFocus()
    QApplication.processEvents()
    assert panel.mic.focusPolicy() == Qt.FocusPolicy.TabFocus
    assert panel.plus.focusPolicy() == Qt.FocusPolicy.TabFocus
    assert panel.send_button.focusPolicy() == Qt.FocusPolicy.TabFocus
    assert panel.prompt.hasFocus()
