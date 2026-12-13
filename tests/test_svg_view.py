"""SVG files render in Visual, explain a broken source, and edit as source."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QLabel

from agent_project.consts import SECTION_FILES
from agent_project.files.viewer import MODE_EDITING, MODE_VISUAL
from agent_project.gui.code_editor import CodeEditor
from agent_project.gui.popups import GlassMenu
from agent_project.gui.svg_error import SvgError
from agent_project.gui.svg_view import SvgView
from agent_project.gui.viewer_consts import LABEL_TRUST_FILE, VIEWER_MODE_LABELS

DATA_ROOT = "/data"
GOOD = "good.svg"
BAD = "bad.svg"
WIDTH = 200
HEIGHT = 50
GOOD_SOURCE = (
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}">\n'
    '<rect width="10" height="10"/>\n</svg>\n'
)
BAD_SOURCE = '<svg xmlns="http://www.w3.org/2000/svg">\n<g>\n'
BAD_LINE = 3
TALLER = GOOD_SOURCE.replace(f'height="{HEIGHT}"', f'height="{HEIGHT * 2}"')


@pytest.fixture
def window(make_window, still_motion):
    window = make_window()
    _virtual, host = window._chat.store.resolve(DATA_ROOT)
    (Path(host) / GOOD).write_text(GOOD_SOURCE, encoding="utf-8")
    (Path(host) / BAD).write_text(BAD_SOURCE, encoding="utf-8")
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


def _trust(window, name: str) -> None:
    window._viewer.trust.trust_file(f"{DATA_ROOT}/{name}")


def test_an_svg_renders_in_visual_and_zooms(window) -> None:
    _open(window, GOOD)
    view = window._viewer_page.zoom_view()
    assert isinstance(view, SvgView)
    assert window._viewer.open_file.mode == MODE_VISUAL
    assert window._topbar.mode_pill.text() == VIEWER_MODE_LABELS[MODE_VISUAL]
    assert view.content_size().width() == WIDTH
    assert view.is_fitted()
    view.zoom_by(2.0)
    window._actions_panel.fit_button.click()
    assert view.is_fitted()
    assert window._actions_panel.fit_button.isVisible()
    assert not window._actions_panel.line_numbers_button.isVisible()


def test_an_invalid_svg_shows_the_line_and_offers_editing(window, menus) -> None:
    _open(window, BAD)
    pane = window._viewer_page.body()
    assert isinstance(pane, SvgError)
    texts = [label.text() for label in pane.findChildren(QLabel)]
    assert any(text.startswith(f"Line {BAD_LINE}:") for text in texts), texts
    pane.edit_button.click()
    assert window._viewer.open_file.mode == MODE_VISUAL
    assert menus[-1].actions()[0].text() == LABEL_TRUST_FILE
    menus[-1].actions()[0].trigger()
    assert window._viewer.open_file.mode == MODE_EDITING


def test_editing_shows_the_source_and_saving_rerenders_visual(window) -> None:
    _trust(window, GOOD)
    _open(window, GOOD)
    window._set_mode(MODE_EDITING)
    editor = window._viewer_page.body()
    assert isinstance(editor, CodeEditor)
    assert editor.toPlainText() == GOOD_SOURCE
    window._actions_panel.line_numbers_button.setChecked(True)
    assert editor.line_numbers_on()
    editor.selectAll()
    editor.insertPlainText(TALLER)
    window._save_open_file()
    window._set_mode(MODE_VISUAL)
    view = window._viewer_page.zoom_view()
    assert view.content_size().height() == HEIGHT * 2
    assert (Path(window._chat.store.resolve(f"{DATA_ROOT}/{GOOD}")[1])).read_text(
        encoding="utf-8"
    ) == TALLER
