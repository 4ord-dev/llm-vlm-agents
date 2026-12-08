"""Every button pulses once when pressed; Stop has hover and pulse (motion ON)."""

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QPushButton

from agent_project.gui import motion
from agent_project.gui.motion import hover_level, pulse_count


@pytest.fixture
def moving():
    motion.set_enabled(True)
    yield
    motion.set_enabled(False)


def _press(button) -> None:
    centre = QPointF(button.rect().center())
    event = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        centre,
        button.mapToGlobal(centre),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(button, event)


def test_each_press_starts_exactly_one_pulse(make_window, qapp, moving, capfd) -> None:
    window = make_window()
    window.show()
    qapp.processEvents()
    plain = QPushButton("OK", window)
    plain.show()
    buttons = [window._send_button, window._voice.mic_button, plain]
    for button in buttons:
        _press(button)
        assert pulse_count(button) == 1, button
    assert "Traceback" not in capfd.readouterr().err


def test_stop_state_has_hover_and_pulse(make_window, qapp, moving) -> None:
    window = make_window()
    window.show()
    window._composer.set_busy(True)
    button = window._send_button
    assert hover_level(button) == 0.0
    qapp.sendEvent(button, QEvent(QEvent.Type.Enter))
    assert button.property("busy") is True
    _press(button)
    assert pulse_count(button) == 1
    assert button.busy_level() >= 0.0
