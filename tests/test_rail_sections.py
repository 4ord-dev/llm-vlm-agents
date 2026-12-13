"""Rail registry: sections, shortcuts, locks, persistence, collapse."""

from __future__ import annotations

from dataclasses import replace

import pytest
from PySide6.QtWidgets import QApplication

from agent_project.consts import (
    SECTION_BLUETOOTH,
    SECTION_CHATS,
    SECTION_DEVICES,
    SECTION_FILES,
    SECTION_MENU,
    SECTION_NONE,
    SECTION_PORTS,
)
from agent_project.gui.rail_sections import LockedSection
from agent_project.settings_store import load_ui

ALL = [
    SECTION_CHATS,
    SECTION_DEVICES,
    SECTION_PORTS,
    SECTION_BLUETOOTH,
    SECTION_MENU,
    SECTION_FILES,
]


def test_every_section_has_button_shortcut_and_accessible_name(make_window) -> None:
    window = make_window()
    assert window._rail.section_ids() == ALL
    for section in window._rail._sections:
        button = window._rail.section_button(section.id)
        assert button.accessibleName() == section.tooltip
        assert section.shortcut
        assert window._rail.has_shortcut(section.shortcut)
        assert section.shortcut in button.toolTip()


def test_milestones_button_sits_directly_above_settings(make_window) -> None:
    rail = make_window()._rail
    layout = rail.layout()
    widgets = [layout.itemAt(i).widget() for i in range(layout.count())]
    names = [w.accessibleName() for w in widgets if w is not None]
    assert names.index("Milestones and demo") + 1 == names.index("Settings")


def test_sections_are_exclusive_and_clicking_the_open_one_collapses(
    make_window,
) -> None:
    window = make_window()
    window.show()
    rail = window._rail
    assert rail.current_section() == SECTION_CHATS
    rail.section_button(SECTION_DEVICES).click()
    assert rail.current_section() == SECTION_DEVICES
    assert not rail.section_button(SECTION_CHATS).isChecked()
    assert window._dock.isVisible()
    rail.section_button(SECTION_DEVICES).click()
    assert rail.current_section() == SECTION_NONE
    assert not window._dock.isVisible()
    rail.section_button(SECTION_PORTS).click()
    assert window._dock.isVisible()


def test_disabled_features_show_lock_and_locked_page(make_window) -> None:
    window = make_window()
    window.show()
    for section_id in (SECTION_DEVICES, SECTION_PORTS, SECTION_BLUETOOTH):
        assert window._rail.section_button(section_id)._locked
    assert not window._rail.section_button(SECTION_CHATS)._locked
    window._rail.select_section(SECTION_DEVICES)
    assert window._dock._stack.currentWidget() is window._dock._locked[SECTION_DEVICES]
    assert isinstance(window._dock._stack.currentWidget(), LockedSection)


def test_enabling_a_feature_unlocks_its_page(make_window) -> None:
    window = make_window()
    window._rail.select_section(SECTION_PORTS)
    window._chat.set_settings(replace(window._chat.settings, feature_ports=True))
    window._apply_appearance()
    assert not window._rail.section_button(SECTION_PORTS)._locked
    assert window._dock._stack.currentWidget() is window._dock.page(SECTION_PORTS)


def test_chats_page_is_the_chat_list(make_window) -> None:
    window = make_window()
    assert window._dock.page(SECTION_CHATS) is window._chat_list


@pytest.mark.parametrize("section", [SECTION_DEVICES, SECTION_NONE])
def test_selected_section_is_restored(make_window, section) -> None:
    first = make_window()
    first.show()
    QApplication.processEvents()
    first._rail.select_section(section)
    first.close()
    assert load_ui()["rail_section"] == section
    second = make_window()
    assert second._rail.current_section() == section


def test_unknown_section_is_ignored(make_window) -> None:
    window = make_window()
    window._rail.select_section("nope")
    assert window._rail.current_section() == SECTION_CHATS


def test_the_insights_button_follows_the_workspace_button(make_window) -> None:
    window = make_window()
    window.show()
    rail = window._rail
    layout = rail.layout()
    widgets = [layout.itemAt(i).widget() for i in range(layout.count())]
    names = [w.accessibleName() if w is not None else "" for w in widgets]
    assert names.index("Insights") == names.index("Workspaces") + 1
    button = rail.section_button(SECTION_MENU)
    assert button.accessibleName() == "Insights"
    button.click()
    assert rail.current_section() == SECTION_MENU
    assert window._dock.page(SECTION_MENU) is window._menu_panel
    assert window._dock._stack.currentWidget() is window._menu_panel


def test_the_usage_row_emits_usage_requested(make_window) -> None:
    window = make_window()
    seen: list[bool] = []
    window._menu_panel.usage_requested.connect(lambda: seen.append(True))
    window._menu_panel.usage_row.click()
    assert seen == [True]


@pytest.mark.parametrize(
    ("section", "setting"),
    [
        (SECTION_DEVICES, "feature_devices"),
        (SECTION_PORTS, "feature_ports"),
        (SECTION_BLUETOOTH, "feature_bluetooth"),
    ],
)
def test_enable_button_flips_flag_persists_and_unlocks(
    make_window, section, setting
) -> None:
    from agent_project.settings_store import read_store_quiet

    window = make_window()
    window._rail.select_section(section)
    locked = window._dock._locked[section]
    assert not getattr(window._chat.settings, setting)
    locked.enable_button.click()
    assert getattr(window._chat.settings, setting)
    assert read_store_quiet()["settings"][setting] is True
    assert window._dock._stack.currentWidget() is window._dock.page(section)
    assert not window._rail.section_button(section)._locked
    others = {"feature_devices", "feature_ports", "feature_bluetooth"} - {setting}
    assert not any(getattr(window._chat.settings, name) for name in others)


def test_enable_is_idempotent(make_window) -> None:
    window = make_window()
    window._rail.select_section(SECTION_PORTS)
    window._enable_section(SECTION_PORTS)
    saved = window._chat.settings
    window._enable_section(SECTION_PORTS)
    assert window._chat.settings is saved
    window._enable_section("nope")
    assert window._chat.settings is saved
