"""The transcript fades to transparent at the window's borders, never to a colour."""

from __future__ import annotations

import pytest
from PySide6.QtGui import QColor, QImage, QPainter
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
    return window


def _opaque(fade) -> QImage:
    image = QImage(fade.size(), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("white"))
    return fade.faded(image)


def _alpha(fade, image: QImage, window_row: int, column: int | None = None) -> int:
    top = fade.mapTo(fade.window(), fade.rect().topLeft()).y()
    x = fade.width() // 2 if column is None else column
    return image.pixelColor(x, window_row - top).alpha()


def test_smoothstep_is_flat_at_both_ends() -> None:
    assert smoothstep(0.0) == 0.0 and smoothstep(1.0) == 1.0
    assert smoothstep(0.5) == pytest.approx(0.5)
    assert edge_alpha(-1.0) == 0 and edge_alpha(2.0) == FULL_ALPHA


@pytest.mark.parametrize("size", SIZES)
def test_the_fade_is_a_child_of_the_column_body_not_a_window_band(
    make_window, qapp, size
) -> None:
    window = _glass_window(make_window, qapp, size)
    assert window._fade.parent() is window._body
    assert not [c for c in window.findChildren(object) if "Edge" in type(c).__name__]


@pytest.mark.parametrize("size", SIZES)
def test_alpha_runs_from_zero_at_each_border_to_one_in_the_middle(
    make_window, qapp, size
) -> None:
    window = _glass_window(make_window, qapp, size)
    fade, height = window._fade, window.height()
    image = _opaque(fade)
    top_band = window._topbar.height() + TOKENS.layout.edge_fade
    bottom_band = window._composer.height() + TOKENS.layout.edge_fade
    column = [_alpha(fade, image, row) for row in range(height)]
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
        assert _alpha(fade, image, row, SIDE_COLUMN) == column[row]
        assert _alpha(fade, image, row, fade.width() - SIDE_COLUMN) == column[row]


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
    window._fade.grab()
    assert fills == []


def test_solid_mode_shows_the_live_transcript_and_no_fade(make_window, qapp) -> None:
    window = _glass_window(make_window, qapp, SIZES[0])
    window._fade.set_active(False)
    assert not window._fade.isVisible()
    assert window._log.graphicsEffect() is None


STEP_AT_TOP_BAR = 8


def test_the_top_alpha_has_no_step_where_the_top_bar_ends(make_window, qapp) -> None:
    window = _glass_window(make_window, qapp, SIZES[0])
    fade = window._fade
    image = _opaque(fade)
    column = [_alpha(fade, image, row) for row in range(window.height())]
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
    before = _alpha_sum(window._fade.grab().toImage())
    window._log.add_agent("hello " * 20)
    QTest.qWait(ANIMATION_WAIT_MS)
    assert _alpha_sum(window._fade.grab().toImage()) > before


def test_a_repaint_without_a_layout_change_reaches_the_fade(make_window, qapp) -> None:
    from PySide6.QtWidgets import QLabel

    window = _glass_window(make_window, qapp, SIZES[0])
    label = QLabel(window._log.viewport())
    label.setGeometry(*LABEL_RECT)
    label.setStyleSheet("background: red;")
    label.show()
    QTest.qWait(REPAINT_WAIT_MS)
    first = window._fade.grab().toImage()
    label.setStyleSheet("background: blue;")
    QTest.qWait(REPAINT_WAIT_MS)
    assert window._fade.grab().toImage() != first
    label.deleteLater()


def test_an_animation_rebuilds_at_most_once_per_frame(make_window, qapp) -> None:
    from agent_project.gui import backdrop

    window = _glass_window(make_window, qapp, SIZES[0])
    QTest.qWait(REPAINT_WAIT_MS)
    before = backdrop.builds()
    window._log.add_agent("hello " * 20)
    QTest.qWait(BUBBLE_ANIMATION_MS)
    assert backdrop.builds() - before <= BUBBLE_ANIMATION_MS // FRAME_MS + 1
