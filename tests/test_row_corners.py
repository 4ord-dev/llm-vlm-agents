"""Hover and connected fills follow the card's rounded corners."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QImage, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from agent_project.consts import GUI_BT_CARD_RADIUS
from agent_project.gui import motion
from agent_project.gui.bluetooth_rows import DeviceEntry, DeviceRow, Drawer, GroupCard

_WIDTH = 300


def _card(rows: int) -> GroupCard:
    entries = [
        DeviceEntry(
            DeviceRow(f"Device {n}", "Headset", "headphones", 3, connected=True),
            Drawer(),
        )
        for n in range(rows)
    ]
    card = GroupCard("Group", entries)
    card.setFixedWidth(_WIDTH)
    card.adjustSize()
    return card


def _paint(card: GroupCard) -> QImage:
    image = QImage(card.size(), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    card.render(image, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
    return image


@pytest.mark.parametrize("rows", [1, 2, 3])
def test_card_corners_stay_transparent(qapp, rows) -> None:
    card = _card(rows)
    for entry in card.entries:
        entry.row.update()
    QApplication.processEvents()
    image = _paint(card)
    top = card.entries[0].mapTo(card, card.entries[0].rect().topLeft())
    last = card.entries[-1]
    bottom = last.mapTo(card, last.rect().bottomRight())
    for x, y in [(top.x(), top.y()), (bottom.x(), bottom.y())]:
        assert image.pixelColor(x, y).alpha() == 0
    middle = card.entries[0].mapTo(card, card.entries[0].rect().center())
    assert image.pixelColor(middle.x(), middle.y()).alpha() > 0
    assert GUI_BT_CARD_RADIUS > 1


def test_only_outer_rows_round_their_corners(qapp) -> None:
    card = _card(3)
    corners = [entry.row.corners for entry in card.entries]
    assert corners == [(True, False), (False, False), (False, True)]


def test_open_drawer_squares_the_last_rows_bottom(qapp) -> None:
    motion.set_enabled(False)
    card = _card(1)
    card.show()
    entry = card.entries[0]
    closed = entry.row._path().boundingRect()
    entry.drawer.note.setText("x")
    entry.drawer.note.show()
    entry.drawer.open()
    for _ in range(4):
        QApplication.processEvents()
    assert entry.drawer.height() > 0
    bottom_left = entry.row.rect().bottomLeft()
    opened = entry.row._path()
    assert opened.contains(QPointF(bottom_left) + QPointF(1, -1))
    assert not _path_with_round_bottom(entry).contains(
        QPointF(bottom_left) + QPointF(1, -1)
    )
    assert closed.height() > 0


def _path_with_round_bottom(entry: DeviceEntry):
    entry.row.set_corners(True, True, None)
    return entry.row._path()
