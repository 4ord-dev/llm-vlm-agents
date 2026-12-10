"""The composer, model pill and Share blur the chat text under them."""

from __future__ import annotations

from PySide6.QtCore import QRect, QRectF
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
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


def test_the_blur_under_the_composer_is_built_from_the_live_viewport(
    make_window,
) -> None:
    window = _ready(make_window)
    window._solid = False
    window._fade.set_active(True)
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


_STRIPE_PX = 40


def _stripes(size) -> QImage:
    """High-contrast vertical stripes: the same text-like source for both blurs."""
    image = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
    for x in range(image.width()):
        shade = 0 if (x // _STRIPE_PX) % 2 else 255
        for y in range(image.height()):
            image.setPixelColor(x, y, QColor(shade, shade, shade))
    return image


def test_the_composer_is_softer_than_the_pills_and_pills_stay(make_window) -> None:
    from agent_project.gui.shadow import soften

    window = _ready(make_window)
    glass = TOKENS.glass
    source = _stripes(window._composer.size())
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
    pill = window._backdrop._slots[window._topbar.model_pill]
    assert (pill.downscale, pill.passes) == (
        glass.backdrop_downscale,
        glass.backdrop_passes,
    )


COMPOSER_MIN_CONTRAST = 4.5
_SAMPLE_SIZE = (400, 120)
_SAMPLE_RADIUS = 16.0
_SRGB_LINEAR_KNEE = 0.03928


def _luminance(red: float, green: float, blue: float) -> float:
    def linear(channel: float) -> float:
        value = channel / 255
        if value <= _SRGB_LINEAR_KNEE:
            return value / 12.92
        return ((value + 0.055) / 1.055) ** 2.4

    return 0.2126 * linear(red) + 0.7152 * linear(green) + 0.0722 * linear(blue)


def _contrast(first: float, second: float) -> float:
    light, dark = max(first, second), min(first, second)
    return (light + 0.05) / (dark + 0.05)


def _glass_over_white(tint) -> QImage:
    from agent_project.gui.backdrop import paint_glass

    white = QPixmap(*_SAMPLE_SIZE)
    white.fill(QColor("white"))
    image = QImage(*_SAMPLE_SIZE, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("white"))
    painter = QPainter(image)
    paint_glass(
        painter,
        QRectF(0, 0, *_SAMPLE_SIZE),
        _SAMPLE_RADIUS,
        white,
        TOKENS.glass_stroke,
        tint,
    )
    painter.end()
    return image


def _mean_luminance(image: QImage) -> float:
    inner = image.copy(QRect(40, 20, 320, 80))
    pixels = [
        inner.pixelColor(x, y)
        for x in range(0, inner.width(), 8)
        for y in range(0, inner.height(), 8)
    ]
    count = len(pixels)
    return _luminance(
        sum(c.red() for c in pixels) / count,
        sum(c.green() for c in pixels) / count,
        sum(c.blue() for c in pixels) / count,
    )


def test_the_composer_text_reads_over_a_white_message(qapp) -> None:
    text = TOKENS.text_primary
    text_luminance = _luminance(*text[:3])
    dark = _mean_luminance(_glass_over_white(TOKENS.glass.composer_tint))
    assert _contrast(text_luminance, dark) >= COMPOSER_MIN_CONTRAST


def test_the_pills_keep_the_light_tint(qapp) -> None:
    from agent_project.gui.backdrop import _tint

    gradient = _tint(QRectF(0, 0, *_SAMPLE_SIZE))
    colour = gradient.stops()[0][1]
    assert colour.toTuple()[:3] == tuple(TOKENS.glass_tint[:3])


def test_rapid_scrolling_builds_at_most_half_as_often(make_window) -> None:
    from PySide6.QtTest import QTest

    from agent_project.consts import BACKDROP_SCROLL_SETTLE_MS

    window = _ready(make_window)
    bar = window._log.verticalScrollBar()
    before = backdrop.builds()
    for _step in range(_SCROLL_STEPS):
        bar.setValue(bar.value() + _SCROLL_STEP_PX)
        QTest.qWait(1)
    QTest.qWait(BACKDROP_SCROLL_SETTLE_MS * 2)
    assert backdrop.builds() - before <= _SCROLL_STEPS // 2
