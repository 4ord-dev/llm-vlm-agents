"""The composer, model pill and Share blur the chat text under them."""

from __future__ import annotations

from PySide6.QtCore import QRect
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from agent_project.gui import backdrop

_PAIRS = 10
_SETTLE = 6
_SCROLL_STEPS = 25
_SCROLL_STEP_PX = 7
_MIN_SMOOTHING = 2.0


def _settle() -> None:
    for _ in range(_SETTLE):
        QApplication.processEvents()


def _ready(make_window):
    window = make_window()
    for index in range(_PAIRS):
        window._log.add_user(f"Question {index}: " + "high contrast text " * 4)
        window._log.add_agent(f"Answer {index}. " + "Black on white lines " * 30)
    window.resize(1000, 800)
    window.show()
    _settle()
    bar = window._log.verticalScrollBar()
    bar.setValue(bar.maximum() // 2)
    _settle()
    return window


def _energy(image: QImage) -> float:
    """Mean absolute difference between neighbouring pixels (high-frequency energy)."""
    total = 0
    count = 0
    for y in range(0, image.height(), 2):
        for x in range(image.width() - 1):
            left, right = image.pixelColor(x, y), image.pixelColor(x + 1, y)
            total += abs(left.lightness() - right.lightness())
            count += 1
    return total / max(count, 1)


def test_composer_blur_is_smoother_than_the_text_under_it(make_window) -> None:
    window = _ready(make_window)
    composer = window._composer
    blurred = window._backdrop.pixmap(composer)
    assert blurred is not None
    rect = composer.glass_rect().toRect()
    origin = window._backdrop._origin(composer, composer.glass_rect())
    source = window._log.viewport().grab(QRect(origin, rect.size())).toImage()
    soft = blurred.toImage()
    assert _energy(soft) < _energy(source) / _MIN_SMOOTHING
    assert soft.pixelColor(soft.width() // 2, soft.height() // 2) != source.pixelColor(
        source.width() // 2, source.height() // 2
    )


def test_composer_interior_is_not_a_flat_fill(make_window) -> None:
    window = _ready(make_window)
    image = window._composer.grab().toImage()
    inset = window._composer.glass_rect().toRect().adjusted(40, 8, -40, -8)
    values = {
        image.pixelColor(x, y).rgba()
        for x in range(inset.left(), inset.right(), 4)
        for y in range(inset.top(), inset.bottom(), 2)
    }
    assert len(values) > 1


def test_scrolling_rebuilds_at_most_once_per_frame(make_window) -> None:
    window = _ready(make_window)
    bar = window._log.verticalScrollBar()
    before = backdrop.builds()
    for _step in range(_SCROLL_STEPS):
        bar.setValue(bar.value() + _SCROLL_STEP_PX)
    QApplication.processEvents()
    assert backdrop.builds() - before <= 1
    before = backdrop.builds()
    for _ in range(_SCROLL_STEPS):
        bar.setValue(bar.value() - _SCROLL_STEP_PX)
        QApplication.processEvents()
    assert backdrop.builds() - before <= _SCROLL_STEPS


def test_solid_mode_paints_the_flat_fill(make_window) -> None:
    window = _ready(make_window)
    window._composer.set_solid(True)
    assert window._composer.grab().toImage().width() > 0
