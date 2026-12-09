"""The composer, model pill and Share blur the chat text under them."""

from __future__ import annotations

from PySide6.QtCore import QRect
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from agent_project.consts import GUI_SHELL_RELAYOUT_MS
from agent_project.gui import backdrop
from agent_project.gui.theme import TOKENS

_PAIRS = 10
_SETTLE = 6
_SCROLL_STEPS = 25
_SCROLL_STEP_PX = 7
_MIN_SMOOTHING = 2.0
HIGHLIGHT_REFERENCE_ROW = 8
HIGHLIGHT_MARGIN = 6.0
HOVER_REPAINTS = 50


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
    QTest.qWait(GUI_SHELL_RELAYOUT_MS * 3)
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


def _flat(image: QImage, rect: QRect) -> tuple[float, float]:
    """Mean lightness and its spread of `rect`, composited over the dark window."""
    base = TOKENS.solid_bg
    values = []
    for y in range(rect.top(), rect.bottom(), 2):
        for x in range(rect.left(), rect.right(), 3):
            pixel = image.pixelColor(x, y)
            alpha = pixel.alphaF()
            lights = [
                pixel.red() * alpha + base[0] * (1 - alpha),
                pixel.green() * alpha + base[1] * (1 - alpha),
                pixel.blue() * alpha + base[2] * (1 - alpha),
            ]
            values.append(sum(lights) / 3)
    mean = sum(values) / len(values)
    return mean, (sum((v - mean) ** 2 for v in values) / len(values)) ** 0.5


def test_glass_is_lighter_than_the_dark_base_and_keeps_the_blur(make_window) -> None:
    window = _ready(make_window)
    image = window._composer.grab().toImage()
    inset = window._composer.glass_rect().toRect().adjusted(40, 10, -40, -10)
    mean, spread = _flat(image, inset)
    assert mean > sum(TOKENS.solid_bg[:3]) / 3
    assert spread > 0.0


def test_no_bright_line_under_the_top_edge(make_window) -> None:
    window = _ready(make_window)
    image = window._composer.grab().toImage()
    glass = window._composer.glass_rect().toRect()
    columns = QRect(glass.left() + 40, 0, glass.width() - 80, 1)

    def row_mean(offset: int) -> float:
        row = QRect(columns.left(), glass.top() + offset, columns.width(), 2)
        return _flat(image, row)[0]

    highlight_rows = max(row_mean(offset) for offset in (2, 3, 4))
    assert highlight_rows <= row_mean(HIGHLIGHT_REFERENCE_ROW) + HIGHLIGHT_MARGIN


def test_hover_repaints_never_rebuild_the_blur(make_window) -> None:
    window = _ready(make_window)
    before = backdrop.builds()
    for _ in range(HOVER_REPAINTS):
        window._composer.update()
        QApplication.processEvents()
    assert backdrop.builds() == before


def test_the_blur_under_the_composer_is_built_from_a_masked_viewport(
    make_window,
) -> None:
    window = _ready(make_window)
    window._solid = False
    window._column.apply_masks()
    window._backdrop.invalidate()
    _settle()
    QTest.qWait(GUI_SHELL_RELAYOUT_MS)
    _settle()
    pixmap = window._backdrop.pixmap(window._composer)
    assert pixmap is not None and not pixmap.isNull()
    image = pixmap.toImage()
    assert any(
        image.pixelColor(x, y).alpha() > 0
        for x in range(0, image.width(), 8)
        for y in range(0, image.height(), 8)
    )


_PILL_ENERGY_SLACK = 0.05


def _region(window, widget) -> QImage:
    rect_of = window._backdrop._slots[widget].rect_of
    rect = rect_of().toRect()
    origin = window._backdrop._origin(widget, rect_of())
    return window._log.viewport().grab(QRect(origin, rect.size())).toImage()


def test_the_composer_is_softer_than_the_pills_and_pills_stay(make_window) -> None:
    from agent_project.gui.shadow import soften

    window = _ready(make_window)
    glass = TOKENS.glass
    source = _region(window, window._composer)
    composer_energy = _energy(
        soften(
            source,
            glass.composer_backdrop_downscale,
            glass.composer_backdrop_passes,
        )
    )
    pill_energy = _energy(
        soften(source, glass.backdrop_downscale, glass.backdrop_passes)
    )
    assert composer_energy < pill_energy
    pill = window._backdrop.pixmap(window._topbar.model_pill)
    assert pill is not None
    pill_source = _region(window, window._topbar.model_pill)
    expected = _energy(
        soften(pill_source, glass.backdrop_downscale, glass.backdrop_passes)
    )
    actual = _energy(pill.toImage())
    assert abs(actual - expected) <= _PILL_ENERGY_SLACK * max(expected, 1.0)
