"""Combo boxes and spin boxes keep their chevrons inside the rounded frame."""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication, QComboBox, QSpinBox, QWidget

from agent_project.gui.theme import TOKENS, build_qss

WIDTH, HEIGHT = 160, 30
BAND = 24
FAR_LEFT = 40
CORNER_TOLERANCE = 16


def _grab(widget: QWidget):
    widget.setStyleSheet(build_qss(TOKENS))
    widget.resize(WIDTH, HEIGHT)
    widget.show()
    QApplication.processEvents()
    return widget.grab().toImage()


@pytest.mark.parametrize("make", [QComboBox, QSpinBox])
def test_the_corners_stay_clear_of_the_square_button(qapp, make) -> None:
    widget = make()
    image = _grab(widget)
    corners = [
        image.pixelColor(x, y)
        for x, y in ((1, 1), (WIDTH - 2, 1), (1, HEIGHT - 2), (WIDTH - 2, HEIGHT - 2))
    ]
    assert all(abs(c.alpha() - corners[0].alpha()) <= CORNER_TOLERANCE for c in corners)
    middle = HEIGHT // 2
    right = image.pixelColor(WIDTH - BAND // 2, middle - 6)
    left = image.pixelColor(WIDTH - BAND - FAR_LEFT, middle - 6)
    assert abs(right.alpha() - left.alpha()) <= CORNER_TOLERANCE
    widget.deleteLater()


def test_the_style_sheet_styles_the_drop_down_and_spin_buttons(qapp) -> None:
    qss = build_qss(TOKENS)
    assert "QComboBox::drop-down" in qss
    assert "QSpinBox::up-button" in qss
    assert "chevron-down" in qss
