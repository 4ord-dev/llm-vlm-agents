"""The mode button opens a menu of the other modes; editing modes need trust."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from agent_project.consts import SECTION_FILES
from agent_project.files.viewer import (
    MODE_EDITING,
    MODE_READING,
    MODE_SPLIT,
    MODE_VISUAL,
)
from agent_project.gui.popups import GlassMenu
from agent_project.gui.viewer_consts import (
    LABEL_TRUST_FILE,
    VIEWER_MODE_LABELS,
)

DATA_ROOT = "/data"
NOTE = "note.md"
ICON = "icon.svg"
PLAIN = "plain.txt"
SVG_SOURCE = '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20"/>\n'
LONG_NOTE = "".join(f"line {number}\n\n" for number in range(200))
TYPED = "typed "


@pytest.fixture
def window(make_window, still_motion):
    window = make_window()
    _virtual, host = window._chat.store.resolve(DATA_ROOT)
    (Path(host) / NOTE).write_text(LONG_NOTE, encoding="utf-8")
    (Path(host) / ICON).write_text(SVG_SOURCE, encoding="utf-8")
    (Path(host) / PLAIN).write_text("hello\n", encoding="utf-8")
    window.resize(900, 700)
    window.show()
    window._rail.select_section(SECTION_FILES)
    QApplication.processEvents()
    yield window


@pytest.fixture
def menus(monkeypatch):
    shown: list[GlassMenu] = []
    monkeypatch.setattr(GlassMenu, "exec", lambda self, *_args: shown.append(self))
    return shown


def _open(window, name: str) -> None:
    window._open_file(f"{DATA_ROOT}/{name}")
    QApplication.processEvents()


def _labels(menu: GlassMenu) -> list[str]:
    return [action.text() for action in menu.actions()]


def _label(mode: str) -> str:
    return VIEWER_MODE_LABELS[mode]


def test_a_markdown_menu_lists_editing_and_split(window, menus) -> None:
    _open(window, NOTE)
    window._topbar.mode_pill.click()
    assert _labels(menus[-1]) == [_label(MODE_EDITING), _label(MODE_SPLIT)]
    assert window._topbar.mode_pill.text() == _label(MODE_READING)
    assert window._viewer.open_file.mode == MODE_READING


def test_an_svg_menu_leaves_out_the_current_mode(window, menus) -> None:
    _open(window, ICON)
    pill = window._topbar.mode_pill
    assert pill.text() == _label(MODE_VISUAL)
    pill.click()
    assert _labels(menus[-1]) == [_label(MODE_EDITING), _label(MODE_SPLIT)]
    window._viewer.trust.trust_file(f"{DATA_ROOT}/{ICON}")
    window._set_mode(MODE_EDITING)
    pill.click()
    assert _labels(menus[-1]) == [_label(MODE_VISUAL), _label(MODE_SPLIT)]


def test_plain_text_has_a_single_item(window, menus) -> None:
    _open(window, PLAIN)
    window._topbar.mode_pill.click()
    assert _labels(menus[-1]) == [_label(MODE_EDITING)]


def test_split_on_an_untrusted_file_asks_for_trust_first(window, menus) -> None:
    _open(window, NOTE)
    window._topbar.mode_pill.click()
    menus[-1].actions()[1].trigger()
    assert window._viewer.open_file.mode == MODE_READING
    assert _labels(menus[-1])[0] == LABEL_TRUST_FILE
    menus[-1].actions()[0].trigger()
    assert window._viewer.open_file.mode == MODE_SPLIT
    assert window._topbar.mode_pill.text() == _label(MODE_SPLIT)


def test_reading_and_visual_never_ask_and_edits_survive(window, menus) -> None:
    window._viewer.trust.trust_file(f"{DATA_ROOT}/{NOTE}")
    _open(window, NOTE)
    window._set_mode(MODE_EDITING)
    editor = window._viewer_page.editor()
    QTest.keyClicks(editor, TYPED)
    window._topbar.mode_pill.click()
    menus[-1].actions()[0].trigger()
    assert window._viewer.open_file.mode == MODE_READING
    assert window._viewer_page.text().startswith(TYPED)
    assert window._viewer.open_file.modified is True
    assert not window._topbar.lock_button.isVisible()


def test_scroll_position_roughly_survives_a_switch(window) -> None:
    window._viewer.trust.trust_file(f"{DATA_ROOT}/{NOTE}")
    _open(window, NOTE)
    bar = window._viewer_page.body().verticalScrollBar()
    bar.setValue(bar.maximum() // 2)
    window._set_mode(MODE_EDITING)
    QApplication.processEvents()
    QTest.qWait(20)
    editor_bar = window._viewer_page.body().verticalScrollBar()
    assert editor_bar.value() > 0
