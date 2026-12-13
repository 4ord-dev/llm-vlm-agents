"""Composer tiles: hover shade, round [x], open on click; chat tiles have no [x]."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from agent_project.consts import (  # noqa: E402
    AGENTIC_HOME_ENV,
    GUI_ATTACH_CANT_OPEN,
    GUI_ATTACH_REMOVE_DIAMETER_PX,
    GUI_ATTACH_REMOVE_HIT_PX,
)
from agent_project.gui.app import AgenticWindow  # noqa: E402
from agent_project.gui.attach_bar import AttachTile  # noqa: E402
from agent_project.gui.motion import hover_level  # noqa: E402

_VIRTUAL = "/data/notes.txt"


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def _hover(tile: AttachTile) -> None:
    QApplication.sendEvent(tile, QEvent(QEvent.Type.Enter))


def _click_remove(tile: AttachTile) -> None:
    point = tile.remove_hit_rect().center().toPoint()
    QTest.mouseClick(tile, Qt.MouseButton.LeftButton, pos=point)


def test_hover_shows_remove_and_raises_overlay(qapp):
    tile = AttachTile(_VIRTUAL, None)
    try:
        assert not tile.remove_visible()
        assert hover_level(tile) == 0
        _hover(tile)
        assert tile.remove_visible()
        assert hover_level(tile) > 0
    finally:
        tile.deleteLater()


def test_remove_hit_target_is_larger_than_circle(qapp):
    assert GUI_ATTACH_REMOVE_HIT_PX >= 20
    assert 16 <= GUI_ATTACH_REMOVE_DIAMETER_PX <= 18


def test_click_remove_emits_removed_not_opened(qapp):
    tile = AttachTile(_VIRTUAL, None)
    removed: list[str] = []
    opened: list[str] = []
    tile.removed.connect(removed.append)
    tile.opened.connect(opened.append)
    try:
        _hover(tile)
        _click_remove(tile)
        assert removed == [_VIRTUAL]
        assert opened == []
    finally:
        tile.deleteLater()


def test_click_body_emits_opened(qapp):
    tile = AttachTile(_VIRTUAL, None)
    removed: list[str] = []
    opened: list[str] = []
    tile.removed.connect(removed.append)
    tile.opened.connect(opened.append)
    try:
        QTest.mouseClick(tile, Qt.MouseButton.LeftButton, pos=QPoint(5, 60))
        assert opened == [_VIRTUAL]
        assert removed == []
    finally:
        tile.deleteLater()


def test_delete_key_removes_focused_tile(qapp):
    tile = AttachTile(_VIRTUAL, None)
    removed: list[str] = []
    tile.removed.connect(removed.append)
    try:
        QTest.keyClick(tile, Qt.Key.Key_Delete)
        QTest.keyClick(tile, Qt.Key.Key_Backspace)
        assert removed == [_VIRTUAL, _VIRTUAL]
    finally:
        tile.deleteLater()


def test_chat_tile_has_no_remove_button(qapp):
    tile = AttachTile(_VIRTUAL, None, removable=False)
    removed: list[str] = []
    opened: list[str] = []
    tile.removed.connect(removed.append)
    tile.opened.connect(opened.append)
    try:
        _hover(tile)
        assert not tile.remove_visible()
        assert hover_level(tile) > 0
        _click_remove(tile)
        QTest.keyClick(tile, Qt.Key.Key_Delete)
        assert removed == []
        assert opened == [_VIRTUAL]
    finally:
        tile.deleteLater()


def test_missing_host_file_shows_toast(qapp, tmp_path: Path, monkeypatch):
    monkeypatch.setenv(AGENTIC_HOME_ENV, str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path)
    window = AgenticWindow()
    try:
        window._open_attachment("/data/attachments/gone.png")
        assert GUI_ATTACH_CANT_OPEN in window._toast.text()
    finally:
        window.close()
        window.deleteLater()
