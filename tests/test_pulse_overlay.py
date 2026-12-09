"""The stop button's pulse lives on its own layer and is never clipped."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from agent_project.gui.frame_clock import frame_clock
from agent_project.gui.pulse_overlay import PulseOverlay

SETTLE_PASSES = 4


_LIVE: list = []


@pytest.fixture(autouse=True)
def stop_pulses(make_window):
    """Runs before make_window deletes the window."""
    del make_window
    yield
    from shiboken6 import isValid

    for window in _LIVE:
        if isValid(window):
            window._composer.pulse.set_running(False)
    _LIVE.clear()


def _ready(make_window):
    window = make_window()
    _LIVE.append(window)
    window.resize(1180, 800)
    window.show()
    for _ in range(SETTLE_PASSES):
        QApplication.processEvents()
    return window


def _busy(window) -> None:
    window._composer.set_busy(True)
    window._composer.send_button.set_busy_state(True)
    for _ in range(SETTLE_PASSES):
        QApplication.processEvents()


def test_idle_overlay_is_hidden_and_off_the_frame_clock(make_window) -> None:
    before = frame_clock().listeners()
    before = frame_clock().listeners()
    window = _ready(make_window)
    overlay = window._composer.pulse
    assert isinstance(overlay, PulseOverlay)
    assert not overlay.isVisible() and not overlay.is_running()
    assert frame_clock().listeners() == before


def test_the_overlay_fits_inside_the_panel_and_covers_the_rings(make_window) -> None:
    window = _ready(make_window)
    panel = window._composer
    _busy(window)
    overlay = panel.pulse
    assert overlay.is_running() and overlay.isVisible()
    assert panel.rect().contains(overlay.geometry())
    reach = overlay.reach()
    assert overlay.width() >= panel.send_button.width() + 2 * reach
    assert overlay.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    assert overlay.parent() is panel and panel.layout().indexOf(overlay) == -1


def test_rings_are_drawn_outside_the_button_edge(make_window) -> None:
    window = _ready(make_window)
    panel = window._composer
    _busy(window)
    panel.send_button.set_busy_state(True)
    image = panel.pulse.grab().toImage()
    reach = panel.pulse.reach()
    centre = image.width() // 2
    drawn = [image.pixelColor(centre, reach - step).alpha() for step in range(1, reach)]
    assert max(drawn) > 0


def test_going_idle_hides_the_overlay_and_leaves_the_clock(make_window) -> None:
    window = _ready(make_window)
    _busy(window)
    before = frame_clock().listeners()
    window._composer.pulse.set_running(False)
    assert not window._composer.pulse.isVisible()
    assert frame_clock().listeners() == before - 1
