"""The edges dissolve to transparency; the solid look fills with the real background."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget

from agent_project.gui.edge_dissolve import EdgeDissolve, edge_alpha
from agent_project.gui.theme import TOKENS, qt_color

WIDTH, HEIGHT, STRIP = 60, 200, 80
SOLID_TOLERANCE = 3
MIN_MEASURABLE_ALPHA = 60
CONTENT = QColor(200, 210, 230)


class _Content(QWidget):
    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), CONTENT)
        painter.end()


def _scene(at_top: bool, transparent: bool, solid: bool = False):
    host = QWidget()
    host.resize(WIDTH, HEIGHT)
    content = _Content(host)
    content.setGeometry(0, 0, WIDTH, HEIGHT)
    strip = EdgeDissolve(
        host, at_top=at_top, transparent_of=lambda: transparent, solid_of=lambda: solid
    )
    strip.setGeometry(0, 0 if at_top else HEIGHT - STRIP, WIDTH, STRIP)
    return host


def _render(host: QWidget, transparent: bool) -> QImage:
    image = QImage(host.size(), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent if transparent else QColor("black"))
    host.render(image)
    return image


def _alphas(image: QImage, rows) -> list[int]:
    return [image.pixelColor(WIDTH // 2, row).alpha() for row in rows]


def test_the_top_edge_is_clear_and_the_alpha_rises_monotonically(qapp) -> None:
    image = _render(_scene(True, True), True)
    alphas = _alphas(image, range(STRIP))
    assert alphas[0] <= 2 and alphas[-1] >= 253
    assert alphas == sorted(alphas)


def test_the_bottom_edge_is_clear_and_the_alpha_falls_toward_it(qapp) -> None:
    image = _render(_scene(False, True), True)
    alphas = _alphas(image, range(HEIGHT - STRIP, HEIGHT))
    assert alphas[-1] <= 2 and alphas[0] >= 253
    assert alphas == sorted(alphas, reverse=True)


def test_the_dissolve_never_darkens_the_colour(qapp) -> None:
    image = _render(_scene(True, True), True)
    for row in range(1, STRIP):
        colour = image.pixelColor(WIDTH // 2, row)
        if colour.alpha() < MIN_MEASURABLE_ALPHA:
            continue
        # un-premultiplied colour stays the content colour: erasing, not tinting
        assert colour.red() >= CONTENT.red() - 2
        assert colour.blue() >= CONTENT.blue() - 2


def test_the_ramp_curve_is_smooth_at_both_ends() -> None:
    assert edge_alpha(0.0) == 255 and edge_alpha(1.0) == 0
    assert edge_alpha(0.02) > 250 and edge_alpha(0.98) < 5


def test_the_solid_look_paints_the_real_background(qapp) -> None:
    host = _scene(True, False, solid=True)
    image = _render(host, False)
    expected = qt_color(TOKENS.solid_bg)
    edge = image.pixelColor(WIDTH // 2, 0)
    assert abs(edge.red() - expected.red()) <= SOLID_TOLERANCE
    assert abs(edge.green() - expected.green()) <= SOLID_TOLERANCE
    assert abs(edge.blue() - expected.blue()) <= SOLID_TOLERANCE


def test_the_gradient_fallback_follows_the_window_gradient(qapp) -> None:
    host = _scene(True, False, solid=False)
    host.show()
    image = _render(host, False)
    top = TOKENS.bg_top
    edge = image.pixelColor(WIDTH // 2, 0)
    assert abs(edge.red() - top[0]) <= SOLID_TOLERANCE
    host.close()


def test_the_strips_let_the_mouse_through(qapp) -> None:
    host = _scene(True, True)
    strip = host.findChild(EdgeDissolve)
    assert strip.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)


def test_no_opacity_effect_on_the_transcript_viewport(make_window) -> None:
    window = make_window()
    assert window._log.viewport().graphicsEffect() is None
