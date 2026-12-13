"""Outlined widgets use one stroke. Translucent QSS borders must not come back."""

from __future__ import annotations

import re

import pytest
from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QFrame, QLabel, QLineEdit, QPushButton

from agent_project.gui.mode_hint import ModeHint
from agent_project.gui.stroke import (
    DOT_DELTA,
    STROKE_WIDTH,
    join_excess,
    rounded_stroke_path,
    stroke_rounded,
)
from agent_project.gui.theme import TOKENS, build_qss, qt_color

_DPRS = (1, 2)
_ALLOW_TRANSLUCENT_RADIUS: frozenset[str] = frozenset()
_SOLID_RGBA = re.compile(r"solid\s+rgba\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*(\d+)\s*\)")


def _render(widget, dpr: int) -> QImage:
    widget.setStyleSheet(build_qss())
    widget.ensurePolished()
    widget.adjustSize()
    if widget.width() < 8 or widget.height() < 8:
        widget.resize(96, 36)
    widget.show()
    image = QImage(
        widget.width() * dpr,
        widget.height() * dpr,
        QImage.Format.Format_ARGB32_Premultiplied,
    )
    image.setDevicePixelRatio(dpr)
    image.fill(Qt.GlobalColor.black)
    painter = QPainter(image)
    widget.render(painter, QPoint(0, 0))
    painter.end()
    return image


def _widgets():
    folder = QPushButton()
    folder.setObjectName("icon-button")
    folder.setCheckable(True)
    folder.setChecked(True)
    folder.setFixedSize(TOKENS.layout.rail_button, TOKENS.layout.rail_button)
    tile = QFrame()
    tile.setObjectName("attach-tile")
    tile.setFixedSize(72, 72)
    toast = QLabel("Saved")
    toast.setObjectName("toast")
    card = QFrame()
    card.setObjectName("bt-card")
    card.setFixedSize(160, 48)
    chip = QPushButton("Summarise")
    chip.setObjectName("suggestion")
    tag = QPushButton("notes.md")
    tag.setObjectName("cite")
    bubble = QFrame()
    bubble.setObjectName("bubble-out")
    bubble.setFixedSize(140, 40)
    pill = QPushButton("Editing")
    pill.setObjectName("pill")
    host = QPushButton()
    hint = ModeHint(host, pill)
    hint._host = host
    hint.resize(hint.sizeHint())
    return [
        QPushButton("Save"),
        pill,
        folder,
        tile,
        toast,
        card,
        chip,
        tag,
        bubble,
        QLineEdit("Name"),
        hint,
    ]


@pytest.mark.parametrize("dpr", _DPRS)
def test_themed_outlines_have_no_join_dots(qapp, dpr: int) -> None:
    for widget in _widgets():
        assert join_excess(_render(widget, dpr)) < DOT_DELTA
        widget.deleteLater()


def test_the_stroke_path_is_inset_by_half_the_width() -> None:
    rect = QRectF(0, 0, 40, 24)
    path = rounded_stroke_path(rect, TOKENS.radii.control, STROKE_WIDTH)
    bounds = path.boundingRect()
    half = STROKE_WIDTH / 2
    assert bounds.left() == pytest.approx(half)
    assert bounds.top() == pytest.approx(half)
    assert bounds.right() == pytest.approx(rect.right() - half)
    assert bounds.bottom() == pytest.approx(rect.bottom() - half)


def test_the_stroke_is_one_antialiased_path(qapp) -> None:
    image = QImage(48, 32, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    path = stroke_rounded(
        painter,
        QRectF(2, 2, 44, 28),
        TOKENS.radii.control,
        qt_color(TOKENS.glass_stroke),
    )
    painter.end()
    assert isinstance(path, QPainterPath)
    assert path.elementCount() > 4
    partial = any(
        0 < image.pixelColor(x, y).alpha() < 255
        for y in range(image.height())
        for x in range(image.width())
    )
    assert partial


def test_translucent_qss_borders_do_not_share_a_radius(qapp) -> None:
    bad: list[str] = []
    for block in build_qss().split("}"):
        if "border-radius" not in block:
            continue
        selector = block.split("{", 1)[0].strip()
        for match in _SOLID_RGBA.finditer(block):
            if int(match.group(1)) >= 255:
                continue
            if selector not in _ALLOW_TRANSLUCENT_RADIUS:
                bad.append(selector)
    assert bad == []
