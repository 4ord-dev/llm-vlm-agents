"""Side panel: overlay shell layout, titles, Esc, stable geometry."""

from __future__ import annotations

from PySide6.QtCore import Qt

from agent_project.consts import SECTION_CHATS, SECTION_NONE, SECTION_PORTS


def test_dock_hidden_after_close_and_never_native(make_window, qapp) -> None:
    window = make_window()
    window.show()
    window._rail.select_section(SECTION_NONE)
    qapp.processEvents()
    assert window._dock.isHidden()
    assert not window._dock.testAttribute(Qt.WidgetAttribute.WA_NativeWindow)


def test_switching_sections_keeps_x_and_width(make_window, qapp) -> None:
    window = make_window()
    window.resize(1180, 800)
    window.show()
    qapp.processEvents()
    before = (window._dock.x(), window._dock.width())
    window._rail.select_section(SECTION_PORTS)
    qapp.processEvents()
    assert (window._dock.x(), window._dock.width()) == before


def test_dock_stays_inside_rail_vertical_span(make_window, qapp) -> None:
    window = make_window()
    window.resize(1180, 800)
    window.show()
    qapp.processEvents()
    top = window._dock.mapTo(window, window._dock.rect().topLeft()).y()
    bottom = top + window._dock.height()
    rail_top = window._rail.mapTo(window, window._rail.rect().topLeft()).y()
    assert top >= rail_top
    assert bottom <= rail_top + window._rail.height()


def test_each_section_has_a_title(make_window, qapp) -> None:
    window = make_window()
    window.show()
    window._rail.select_section(SECTION_PORTS)
    qapp.processEvents()
    assert window._dock.title_label.text()
    window._rail.select_section(SECTION_CHATS)
    assert window._dock.title_label.text()


def test_escape_closes_idle_panel(make_window, qapp) -> None:
    window = make_window()
    window.show()
    window._rail.select_section(SECTION_PORTS)
    window._stop()
    assert window._rail.current_section() == SECTION_NONE


def test_the_dock_title_is_filled_on_startup(make_window) -> None:
    window = make_window()
    assert window._rail.current_section() == SECTION_CHATS
    assert window._dock.title_label.text() == "Chats"
