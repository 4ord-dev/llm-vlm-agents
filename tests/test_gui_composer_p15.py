"""Composer and tooltip polish: icons, equal buttons, glass popups, height."""

import os
import re
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, Qt  # noqa: E402
from PySide6.QtGui import QHelpEvent  # noqa: E402
from PySide6.QtWidgets import QMenu, QPushButton  # noqa: E402

from agent_project.consts import GUI_COMPOSER_MAX_FRACTION  # noqa: E402
from agent_project.gui import icons  # noqa: E402
from agent_project.gui.popups import GlassMenu, TooltipFilter  # noqa: E402
from agent_project.gui.theme import GLASS_QSS, TOKENS  # noqa: E402

_CENTRE_TOLERANCE_PX = 0.5
_GUI_SOURCES = Path(__file__).parents[1] / "src" / "agent_project" / "gui"


def test_icons_are_centred_on_their_ink(qapp) -> None:
    middle = TOKENS.layout.icon_size / 2
    for name in icons.icon_names():
        x, y = icons.ink_centroid(icons.icon_pixmap(name))
        assert abs(x - middle) <= _CENTRE_TOLERANCE_PX, name
        assert abs(y - middle) <= _CENTRE_TOLERANCE_PX, name


def test_composer_buttons_share_one_size_and_have_no_text(make_window) -> None:
    window = make_window()
    panel = window._composer
    size = TOKENS.layout.composer_button
    for button in (panel.plus, panel.mic, panel.send_button):
        assert (button.width(), button.height()) == (size, size) or (
            button.minimumWidth(),
            button.minimumHeight(),
        ) == (size, size)
        assert button.text() == ""
        assert not button.icon().isNull()


def test_rail_buttons_use_icons_not_text(make_window) -> None:
    window = make_window()
    for button in window._rail.findChildren(QPushButton):
        assert button.text() == ""
        assert not button.icon().isNull()


def test_no_plain_qmenu_is_built_in_the_gui() -> None:
    for source in _GUI_SOURCES.glob("*.py"):
        if source.name == "popups.py":
            continue
        assert not re.search(r"=\s*QMenu\(", source.read_text(encoding="utf-8")), source


def test_menus_are_glass(make_window) -> None:
    window = make_window()
    menus = window._rail.findChildren(QMenu) + window._composer.findChildren(QMenu)
    assert menus
    assert all(isinstance(menu, GlassMenu) for menu in menus)


def test_qss_has_no_native_tooltip_rule() -> None:
    assert "QToolTip" not in GLASS_QSS


def test_tooltip_filter_shows_the_glass_card(make_window, qapp) -> None:
    window = make_window()
    window.show()
    tooltips = TooltipFilter(qapp)
    button = window._composer.send_button
    event = QHelpEvent(
        QEvent.Type.ToolTip, QPoint(3, 3), button.mapToGlobal(QPoint(3, 3))
    )
    assert tooltips.eventFilter(button, event) is True
    assert tooltips.tip.isVisible()
    assert tooltips.tip.text() == button.toolTip()
    tooltips.eventFilter(button, QEvent(QEvent.Type.Leave))
    assert not tooltips.tip.isVisible()


def test_composer_is_not_native_glass(make_window) -> None:
    window = make_window()
    window.show()
    assert id(window._composer) not in window._glass.panel_active


def test_composer_grows_clamps_and_shrinks(make_window) -> None:
    window = make_window()
    window.show()
    prompt = window._prompt
    empty = prompt.height()
    assert empty >= TOKENS.layout.composer_button
    prompt.setPlainText("\n".join(["line"] * 3))
    three = prompt.height()
    assert three > empty
    prompt.setPlainText("\n".join(["line"] * (40)))
    capped = prompt.height()
    assert capped > three
    prompt.setPlainText("\n".join(["line"] * (60)))
    assert prompt.height() == capped
    prompt.setPlainText("")
    assert prompt.height() == empty


def test_composer_grows_upward(make_window, qapp) -> None:
    window = make_window()
    window.show()
    qapp.processEvents()
    bottom = window._composer.geometry().bottom()
    window._prompt.setPlainText("a\nb\nc\nd")
    qapp.processEvents()
    assert window._composer.geometry().bottom() == bottom


def _centre_y(widget, panel) -> float:
    return widget.mapTo(panel, widget.rect().center()).y()


def test_single_line_text_is_centred_on_the_button_row(make_window, qapp) -> None:
    window = make_window()
    window.show()
    qapp.processEvents()
    prompt, panel = window._prompt, window._composer
    prompt.setPlainText("x")
    caret = prompt.cursorRect()
    caret_y = prompt.viewport().mapTo(panel, caret.center()).y()
    assert abs(caret_y - _centre_y(window._composer.plus, panel)) <= 1
    assert prompt.font().pixelSize() == TOKENS.fonts.composer == 15


def test_long_paste_stops_at_half_the_window_without_a_scrollbar(
    make_window, qapp
) -> None:
    window = make_window()
    window.resize(1180, 800)
    window.show()
    qapp.processEvents()
    window._prompt.setPlainText("\n".join(["line"] * 60))
    qapp.processEvents()
    qapp.processEvents()
    window.layout().activate()
    content = window._column.content_height()
    ratio = window._composer.height() / content
    assert 0.45 <= ratio <= GUI_COMPOSER_MAX_FRACTION + 0.005
    bar = window._prompt.verticalScrollBar()
    assert bar.maximum() > 0
    assert (
        window._prompt.verticalScrollBarPolicy()
        == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    )
    window._prompt.setPlainText("")
    assert window._prompt.height() == TOKENS.layout.composer_button


def test_short_text_never_fades_the_bottom(make_window, qapp) -> None:
    window = make_window()
    window.show()
    for lines in (1, 2, 3, 5, 10):
        window._prompt.setPlainText("\n".join(["word"] * lines))
        qapp.processEvents()
        assert window._prompt.fade_edges_active() == (False, False), lines


def test_long_text_fades_only_the_hidden_side(make_window, qapp) -> None:
    window = make_window()
    window.resize(1180, 800)
    window.show()
    prompt = window._prompt
    prompt.setPlainText("\n".join(["line"] * 80))
    qapp.processEvents()
    assert prompt.fade_edges_active() == (False, True)
    prompt.verticalScrollBar().setValue(prompt.verticalScrollBar().maximum() // 2)
    prompt.moveCursor(prompt.textCursor().MoveOperation.NextCharacter)
    qapp.processEvents()
    top, bottom = prompt.fade_edges_active()
    assert top or bottom


def test_focus_ring_follows_focus(make_window, qapp) -> None:
    window = make_window()
    window.show()
    panel = window._composer
    window._prompt.clearFocus()
    qapp.processEvents()
    assert panel.focus_ring_level() == 0.0
    window._prompt.setFocus()
    qapp.processEvents()
    assert panel.focus_ring_level() == 1.0


def test_shadow_pixmap_is_built_once_per_size(make_window, qapp) -> None:
    from agent_project.gui import shadow

    window = make_window()
    window.show()
    qapp.processEvents()
    window._composer.repaint()
    before = shadow.builds()
    for _ in range(5):
        window._composer.repaint()
    assert shadow.builds() == before
