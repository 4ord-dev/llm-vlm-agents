"""The transcript fades to transparent at the window's borders, never to a colour."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtTest import QTest

from agent_project.gui import transcript_fade
from agent_project.gui.edge_dissolve import FULL_ALPHA, edge_alpha, smoothstep
from agent_project.gui.theme import TOKENS

SIZES = ((1000, 700), (1400, 900))
SIDE_COLUMN = 5
CLOSE_TO_BORDER = 10


def _glass_window(make_window, qapp, size):
    window = make_window()
    window.resize(*size)
    window.show()
    qapp.processEvents()
    window._stack.setCurrentWidget(window._log)
    window._body.layout().activate()
    window._fade.set_active(True)
    window._log.resize(window._log.size())
    return window


def _opaque(window) -> QImage:
    image = QImage(window._log.size(), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("white"))
    return window._fade.faded(image)


def _alpha(window, image: QImage, window_row: int, column: int | None = None) -> int:
    top = window._log.mapTo(window, window._log.rect().topLeft()).y()
    x = image.width() // 2 if column is None else column
    return image.pixelColor(x, window_row - top).alpha()


def test_smoothstep_is_flat_at_both_ends() -> None:
    assert smoothstep(0.0) == 0.0 and smoothstep(1.0) == 1.0
    assert smoothstep(0.5) == pytest.approx(0.5)
    assert edge_alpha(-1.0) == 0 and edge_alpha(2.0) == FULL_ALPHA


@pytest.mark.parametrize("size", SIZES)
def test_the_fade_is_one_live_effect_on_the_scroll_area(
    make_window, qapp, size
) -> None:
    window = _glass_window(make_window, qapp, size)
    assert isinstance(window._log.graphicsEffect(), transcript_fade._FadeEffect)
    assert window._log.viewport().graphicsEffect() is None
    assert not [c for c in window.findChildren(object) if "Edge" in type(c).__name__]


@pytest.mark.parametrize("size", SIZES)
def test_alpha_runs_from_zero_at_each_border_to_one_in_the_middle(
    make_window, qapp, size
) -> None:
    window = _glass_window(make_window, qapp, size)
    height = window.height()
    image = _opaque(window)
    top_band = window._topbar.height() + TOKENS.layout.edge_fade
    bottom_band = window._composer.height() + TOKENS.layout.edge_fade
    column = [_alpha(window, image, row) for row in range(height)]
    assert column[0] == 0 and column[-1] == 0
    assert column[CLOSE_TO_BORDER] > 0 and column[-1 - CLOSE_TO_BORDER] > 0
    assert column[: top_band + 1] == sorted(column[: top_band + 1])
    assert column[top_band] == FULL_ALPHA
    assert column[height - 1 - bottom_band] == FULL_ALPHA
    assert column[height - 1 - bottom_band :] == sorted(
        column[height - 1 - bottom_band :], reverse=True
    )
    assert all(a == FULL_ALPHA for a in column[top_band : height - 1 - bottom_band])
    for row in (height - 1 - CLOSE_TO_BORDER, height - bottom_band // 2):
        assert _alpha(window, image, row, SIDE_COLUMN) == column[row]
        assert _alpha(window, image, row, image.width() - SIDE_COLUMN) == column[row]


def test_the_fade_never_paints_a_background_colour(
    make_window, qapp, monkeypatch
) -> None:
    window = _glass_window(make_window, qapp, SIZES[0])
    fills: list[object] = []

    class Spy(QPainter):
        def fillRect(self, *args) -> None:  # noqa: N802 - Qt naming
            fills.append(args)
            super().fillRect(*args)

    monkeypatch.setattr(transcript_fade, "QPainter", Spy)
    window._log.grab()
    assert fills == []


def test_solid_mode_shows_the_live_transcript_and_no_fade(make_window, qapp) -> None:
    window = _glass_window(make_window, qapp, SIZES[0])
    window._fade.set_active(False)
    assert window._log.graphicsEffect() is None


STEP_AT_TOP_BAR = 8


def test_the_top_alpha_has_no_step_where_the_top_bar_ends(make_window, qapp) -> None:
    window = _glass_window(make_window, qapp, SIZES[0])
    image = _opaque(window)
    column = [_alpha(window, image, row) for row in range(window.height())]
    edge = window._topbar.height()
    assert max(abs(column[row + 1] - column[row]) for row in range(edge + 4)) <= (
        STEP_AT_TOP_BAR
    )
    assert column[edge] > 0


ANIMATION_WAIT_MS = 400
REPAINT_WAIT_MS = 80
FRAME_MS = 16
BUBBLE_ANIMATION_MS = 200
LABEL_RECT = (100, 300, 200, 40)


def _alpha_sum(image: QImage) -> int:
    return sum(
        image.pixelColor(x, y).alpha()
        for x in range(0, image.width(), 4)
        for y in range(0, image.height(), 4)
    )


def test_a_new_reply_shows_without_any_scrolling(make_window, qapp) -> None:
    window = _glass_window(make_window, qapp, SIZES[0])
    before = _alpha_sum(window._log.grab().toImage())
    window._log.add_agent("hello " * 20)
    QTest.qWait(ANIMATION_WAIT_MS)
    assert _alpha_sum(window._log.grab().toImage()) > before


def test_a_repaint_without_a_layout_change_is_live(make_window, qapp) -> None:
    from PySide6.QtWidgets import QLabel

    window = _glass_window(make_window, qapp, SIZES[0])
    label = QLabel(window._log.viewport())
    label.setGeometry(*LABEL_RECT)
    label.setStyleSheet("background: red;")
    label.show()
    QTest.qWait(REPAINT_WAIT_MS)
    first = window._log.grab().toImage()
    label.setStyleSheet("background: blue;")
    QTest.qWait(REPAINT_WAIT_MS)
    assert window._log.grab().toImage() != first
    label.deleteLater()


def test_the_ramp_is_built_once_for_repeated_frames(
    make_window, qapp, monkeypatch
) -> None:
    window = _glass_window(make_window, qapp, SIZES[0])
    built: list[int] = []
    original = window._fade.ramp_image
    monkeypatch.setattr(
        window._fade, "ramp_image", lambda *a: (built.append(1), original(*a))[1]
    )
    window._log.grab()
    window._log.grab()
    window._log.grab()
    assert len(built) <= 1


def test_an_animation_rebuilds_at_most_once_per_frame(make_window, qapp) -> None:
    from agent_project.gui import backdrop

    window = _glass_window(make_window, qapp, SIZES[0])
    QTest.qWait(REPAINT_WAIT_MS)
    before = backdrop.builds()
    window._log.add_agent("hello " * 20)
    QTest.qWait(BUBBLE_ANIMATION_MS)
    assert backdrop.builds() - before <= BUBBLE_ANIMATION_MS // FRAME_MS + 1


RETINA = 2.0
HIGH_DENSITY_SIZE = (200, 400)


def _white_pixmap(width: int, height: int) -> QPixmap:
    """A pixmap with an alpha channel (as Qt's effect sources have), density 2."""
    pixmap = QPixmap(width, height)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.fillRect(pixmap.rect(), QColor("white"))
    painter.end()
    pixmap.setDevicePixelRatio(RETINA)
    return pixmap


def _edge_ramp(rows: int) -> QImage:
    ramp = QImage(1, rows, QImage.Format.Format_ARGB32_Premultiplied)
    for row in range(rows):
        edge = min(row, rows - 1 - row) / (rows / 10)
        ramp.setPixel(0, row, edge_alpha(edge) << 24)
    return ramp


def _alphas(target) -> list[int]:
    image = target.toImage() if hasattr(target, "toImage") else target
    return [image.pixelColor(10, row).alpha() for row in range(image.height())]


def test_apply_ramp_reaches_both_borders_on_a_retina_pixmap() -> None:
    pixmap = _white_pixmap(*HIGH_DENSITY_SIZE)
    transcript_fade.apply_ramp(pixmap, _edge_ramp(HIGH_DENSITY_SIZE[1]))
    column = _alphas(pixmap)
    assert column[0] == 0 and column[-1] == 0
    assert column[len(column) // 2] == FULL_ALPHA
    assert 0 < column[len(column) // 20] < FULL_ALPHA


def test_apply_ramp_reaches_both_borders_on_a_retina_image() -> None:
    image = QImage(*HIGH_DENSITY_SIZE, QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(RETINA)
    image.fill(QColor("white"))
    transcript_fade.apply_ramp(image, _edge_ramp(HIGH_DENSITY_SIZE[1]))
    column = _alphas(image)
    assert column[0] == 0 and column[-1] == 0
    assert column[len(column) // 2] == FULL_ALPHA


def test_the_effect_fades_the_last_device_row_at_double_density(
    make_window, qapp, monkeypatch
) -> None:
    window = _glass_window(make_window, qapp, SIZES[0])
    captured: list[QImage] = []
    original = transcript_fade.apply_ramp

    def spy(target, ramp) -> None:
        original(target, ramp)
        captured.append(target.copy() if isinstance(target, QImage) else target)

    monkeypatch.setattr(transcript_fade, "apply_ramp", spy)
    source = _white_pixmap(window._log.width() * 2, window._log.height() * 2)
    effect = window._log.graphicsEffect()
    monkeypatch.setattr(effect, "sourcePixmap", lambda *_a, **_k: source)
    window._log.grab()
    last = captured[-1]
    assert last.pixelColor(10, last.height() - 1).alpha() == 0
