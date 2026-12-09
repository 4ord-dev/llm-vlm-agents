"""Dark fades at window level: full width, mirrored, never erasing, in stack order."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget

from agent_project.gui.edge_dissolve import EdgeDissolve, edge_alpha
from agent_project.gui.theme import TOKENS, qt_color

WIDTH, HEIGHT, STRIP = 60, 200, 80
SOLID_TOLERANCE = 3
MIRROR_TOLERANCE = 2
SIZES = ((1000, 700), (1400, 900))


def _scene(at_top: bool, solid: bool = True) -> QWidget:
    host = QWidget()
    host.resize(WIDTH, HEIGHT)
    strip = EdgeDissolve(host, at_top=at_top, solid_of=lambda: solid)
    strip.setGeometry(0, 0 if at_top else HEIGHT - STRIP, WIDTH, STRIP)
    return host


def _profile(strip: EdgeDissolve) -> list[QColor]:
    image = QImage(strip.size(), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    strip.render(image)
    return [image.pixelColor(strip.width() // 2, row) for row in range(strip.height())]


def _bands(window) -> tuple[EdgeDissolve, EdgeDissolve]:
    top, bottom = window._edges
    return top, bottom


def _shown(make_window, qapp, size) -> object:
    window = make_window()
    window.resize(*size)
    window.show()
    qapp.processEvents()
    return window


def test_the_top_edge_is_opaque_and_the_alpha_falls_inward(qapp) -> None:
    host = _scene(True)
    alphas = [c.alpha() for c in _profile(host.findChild(EdgeDissolve))]
    assert alphas[0] >= 253 and alphas[-1] <= 2
    assert alphas == sorted(alphas, reverse=True)


def test_the_bottom_edge_is_opaque_at_the_border(qapp) -> None:
    host = _scene(False)
    alphas = [c.alpha() for c in _profile(host.findChild(EdgeDissolve))]
    assert alphas[-1] >= 253 and alphas[0] <= 2
    assert alphas == sorted(alphas)


def test_the_fade_is_the_solid_background_colour(qapp) -> None:
    host = _scene(True)
    edge = _profile(host.findChild(EdgeDissolve))[0]
    expected = qt_color(TOKENS.solid_bg)
    assert abs(edge.red() - expected.red()) <= SOLID_TOLERANCE
    assert abs(edge.green() - expected.green()) <= SOLID_TOLERANCE
    assert abs(edge.blue() - expected.blue()) <= SOLID_TOLERANCE


def test_the_gradient_fade_follows_the_window_gradient(qapp) -> None:
    host = _scene(True, solid=False)
    host.show()
    edge = _profile(host.findChild(EdgeDissolve))[0]
    assert abs(edge.red() - TOKENS.bg_top[0]) <= SOLID_TOLERANCE
    host.close()


def test_the_ramp_curve_is_smooth_at_both_ends() -> None:
    assert edge_alpha(0.0) == 255 and edge_alpha(1.0) == 0
    assert edge_alpha(0.02) > 250 and edge_alpha(0.98) < 5


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("dock_open", [True, False])
def test_both_bands_span_the_window_in_the_same_height(
    make_window, qapp, size, dock_open
) -> None:
    window = _shown(make_window, qapp, size)
    window._shell.set_open(dock_open)
    qapp.processEvents()
    top, bottom = _bands(window)
    band = window._topbar.height() + TOKENS.layout.edge_fade
    assert top.parent() is window and bottom.parent() is window
    assert top.geometry() == QRect(0, 0, window.width(), band)
    assert bottom.geometry() == QRect(0, window.height() - band, window.width(), band)
    assert top.height() == bottom.height() == band


def test_the_bottom_band_is_the_top_band_upside_down(make_window, qapp) -> None:
    window = _shown(make_window, qapp, SIZES[0])
    window._solid = True
    top, bottom = _bands(window)
    up = _profile(top)
    down = list(reversed(_profile(bottom)))
    assert len(up) == len(down)
    for first, second in zip(up, down, strict=True):
        assert abs(first.alpha() - second.alpha()) <= MIRROR_TOLERANCE
        assert abs(first.red() - second.red()) <= MIRROR_TOLERANCE
        assert abs(first.green() - second.green()) <= MIRROR_TOLERANCE
        assert abs(first.blue() - second.blue()) <= MIRROR_TOLERANCE


@pytest.mark.parametrize("solid", [True, False])
def test_no_band_erases_with_destination_out(
    make_window, qapp, monkeypatch, solid
) -> None:
    modes: list[QPainter.CompositionMode] = []
    original = QPainter.setCompositionMode

    def spy(self, mode):
        modes.append(mode)
        return original(self, mode)

    monkeypatch.setattr(QPainter, "setCompositionMode", spy)
    window = _shown(make_window, qapp, SIZES[0])
    window._solid = solid
    for band in _bands(window):
        _profile(band)
    assert QPainter.CompositionMode.CompositionMode_DestinationOut not in modes


def test_the_bands_sit_above_the_content_and_below_the_controls(
    make_window, qapp
) -> None:
    window = _shown(make_window, qapp, SIZES[0])
    order = window.children()
    top, bottom = _bands(window)
    content = (window._column, window._rail, window._shell._clip)
    controls = (window._topbar, window._composer)
    for band in (top, bottom):
        for widget in content:
            assert order.index(band) > order.index(widget)
        for widget in controls:
            assert order.index(band) < order.index(widget)


def test_the_bands_let_the_mouse_through(make_window, qapp) -> None:
    window = _shown(make_window, qapp, SIZES[0])
    for band in _bands(window):
        assert band.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)


def test_no_opacity_effect_on_the_transcript_viewport(make_window) -> None:
    window = make_window()
    assert window._log.viewport().graphicsEffect() is None
