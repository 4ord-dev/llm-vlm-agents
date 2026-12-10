"""Liquid Glass window: chrome, model pill, actions, composer, theme, glass fallback."""

import os
import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QtMsgType, qInstallMessageHandler  # noqa: E402
from PySide6.QtWidgets import (
    QApplication,
    QMenu,
    QStatusBar,
    QToolBar,
    QWidget,
)

from agent_project.consts import (  # noqa: E402
    GUI_ACTION_EDIT_COPY,
    GUI_ACTION_EDIT_CUT,
    GUI_ACTION_EDIT_PASTE,
    GUI_ACTION_EDIT_SELECT_ALL,
    GUI_ACTION_SEND,
    GUI_ACTION_STOP,
    GUI_ACTION_TOGGLE_CHATS,
    GUI_ACTION_USAGE_CSV,
    GUI_ACTION_USAGE_JSON,
    GUI_PROVIDER_LABELS,
    PROVIDER_LOCAL,
    PROVIDER_OPENROUTER,
)
from agent_project.gui import app as gui_app  # noqa: E402
from agent_project.gui import glass  # noqa: E402
from agent_project.gui.actions import ACTION_IDS  # noqa: E402
from agent_project.gui.app import AgenticWindow  # noqa: E402
from agent_project.gui.chat_groups import group_chats  # noqa: E402
from agent_project.gui.theme import TOKENS, build_qss  # noqa: E402
from agent_project.settings import copy_settings  # noqa: E402

_HEX_COLOUR = re.compile(r"#[0-9a-fA-F]{6}\b")
# The usage exports sit in the Share menu only while the Usage page is shown.
_WINDOW_ONLY_ACTIONS = {
    GUI_ACTION_SEND,
    GUI_ACTION_STOP,
    GUI_ACTION_TOGGLE_CHATS,
    GUI_ACTION_USAGE_CSV,
    GUI_ACTION_USAGE_JSON,
}
# The edit actions exist only in the macOS menu bar.
if sys.platform != "darwin":
    _WINDOW_ONLY_ACTIONS.update(
        {
            GUI_ACTION_EDIT_CUT,
            GUI_ACTION_EDIT_COPY,
            GUI_ACTION_EDIT_PASTE,
            GUI_ACTION_EDIT_SELECT_ALL,
        }
    )


def test_window_has_no_status_bar_or_toolbar(make_window) -> None:
    window = make_window()
    assert isinstance(window, QWidget)
    assert window.findChildren(QStatusBar) == []
    assert window.findChildren(QToolBar) == []
    assert not hasattr(window, "statusBar")


def test_model_pill_shows_settings_and_tooltip_stats(make_window) -> None:
    window = make_window()
    pill = window._topbar.model_pill
    provider, model = window._chat.model_label
    assert GUI_PROVIDER_LABELS[provider] in pill.text()
    assert model in pill.text()
    window._topbar.model_pill.set_stats("3 steps")
    assert pill.toolTip() == "3 steps"


def test_pill_menu_switches_provider_and_rebuilds_client(make_window) -> None:
    window = make_window()
    settings = copy_settings(window._chat.settings)
    settings.local_model = "local-gguf"
    window._chat.set_settings(settings)
    window._chat._client = object()
    window._update_status()
    menu = window._topbar.model_pill.build_menu()
    labels = [action.text() for action in menu.actions() if action.text()]
    assert any("Local" in text and "local-gguf" in text for text in labels)
    assert "Test connection" in labels and "Settings…" in labels
    local = next(a for a in menu.actions() if a.text().startswith("Local"))
    local.trigger()
    assert window._chat.settings.provider == PROVIDER_LOCAL
    assert window._chat._client is None
    assert "Local" in window._topbar.model_pill.text()


def test_pill_switch_without_model_opens_settings(make_window, monkeypatch) -> None:
    window = make_window()
    opened: list[bool] = []
    monkeypatch.setattr(window, "_open_settings", lambda: opened.append(True))
    window._switch_provider(PROVIDER_LOCAL)
    assert opened == [True]
    assert window._chat.settings.provider == PROVIDER_OPENROUTER


def _reachable_actions(window: AgenticWindow) -> set:
    found = set()
    menus = list(window.findChildren(QMenu))
    if window._menubar is not None:
        menus += [a.menu() for a in window._menubar.actions() if a.menu()]
    for menu in menus:
        found.update(menu.actions())
    return found


@pytest.mark.parametrize("action_id", ACTION_IDS)
def test_every_action_is_registered_and_reachable(
    make_window, monkeypatch, action_id: str
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        AgenticWindow,
        "_handlers",
        lambda self: {key: (lambda k=key: calls.append(k)) for key in ACTION_IDS},
    )
    window = make_window()
    action = window.actions_by_id[action_id]
    action.setEnabled(True)
    action.trigger()
    assert calls == [action_id]
    if action_id in _WINDOW_ONLY_ACTIONS:
        return
    assert action in _reachable_actions(window)


def test_send_button_and_rail_toggle_reach_window_only_actions(
    make_window, monkeypatch
) -> None:
    window = make_window()
    sent: list[bool] = []
    monkeypatch.setattr(window, "_send", lambda: sent.append(True))
    window._send_button.click()
    assert sent == [True]
    window.show()
    assert window._chat_list.isVisible()
    window.actions_by_id[GUI_ACTION_TOGGLE_CHATS].trigger()
    assert not window._chat_list.isVisible()


def test_composer_send_and_stop_state(make_window) -> None:
    window = make_window()
    composer = window._composer
    assert composer.send_button.accessibleName() == "Send"
    assert composer.prompt.isEnabled()
    composer.set_busy(True)
    assert composer.send_button.accessibleName() == "Stop"
    assert composer.send_button.property("busy") is True
    assert not composer.prompt.isEnabled()
    composer.set_busy(False)
    assert composer.send_button.accessibleName() == "Send"
    assert composer.prompt.isEnabled()


def test_empty_state_swaps_with_transcript_and_suggests(make_window, qapp) -> None:
    window = make_window()
    assert window._stack.currentWidget() is window._empty
    window._empty.chips[0].click()
    assert window._prompt.text() == window._empty.chips[0].text()
    window._log.add_user("hi")
    assert window._stack.currentWidget() is window._log
    window._log.clear_messages()
    assert window._stack.currentWidget() is window._empty


def test_narrow_window_collapses_chat_panel(make_window, qapp) -> None:
    window = make_window()
    window.resize(1200, 700)
    window.show()
    qapp.processEvents()
    assert window._chat_list.isVisible()
    window.resize(TOKENS.layout.narrow_window, 700)
    qapp.processEvents()
    assert not window._chat_list.isVisible()


def test_theme_tokens_produce_valid_qss(qapp) -> None:
    messages: list[str] = []

    def collect(kind, _context, message) -> None:
        if kind in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg):
            messages.append(message)

    previous = qInstallMessageHandler(collect)
    try:
        probe = QWidget()
        probe.setStyleSheet(build_qss())
        probe.show()
        qapp.processEvents()
        probe.close()
    finally:
        qInstallMessageHandler(previous)
    assert not [m for m in messages if "parse" in m.lower()]
    qss = build_qss()
    assert qss.count("{") == qss.count("}")
    assert f"border-radius: {TOKENS.radii.bubble}px" in qss


def test_gui_modules_hold_no_colour_literals() -> None:
    folder = Path(gui_app.__file__).parent
    offenders = []
    for path in folder.glob("*.py"):
        if path.name == "theme.py":
            continue
        text = path.read_text(encoding="utf-8")
        if "rgba(" in text or _HEX_COLOUR.search(text):
            offenders.append(path.name)
    assert offenders == []


def test_glass_is_a_no_op_without_the_extra(qapp, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, glass.GLASS_LIBRARY_MODULE, None)
    controller = glass.GlassController("auto")
    probe = QWidget()
    assert controller.wanted is False
    controller.prepare(probe)
    controller.activate(probe, 16)
    assert controller.window_active is False


def test_glass_is_off_on_other_platforms_and_when_disabled(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert glass.native_glass_possible("auto") is False
    assert glass.apply_windows_backdrop(QWidget()) is False
    monkeypatch.setattr(sys, "platform", "darwin")
    assert glass.native_glass_possible("off") is False


def test_solid_setting_switches_panels(make_window) -> None:
    window = make_window()
    settings = copy_settings(window._chat.settings)
    settings.translucency = "off"
    window._chat.set_settings(settings)
    window._apply_translucency()
    assert window._solid is True
    assert window._composer._solid is True


def test_group_chats_by_day_and_query() -> None:
    now = datetime(2026, 12, 6, 12, 0).astimezone()

    def stamp(days: int) -> str:
        moment = now.astimezone(UTC) - timedelta(days=days)
        return moment.strftime("%Y-%m-%dT%H:%M:%S.000000000+00:00")

    chats = [
        {"id": "a", "title": "Printer", "prompted_at": stamp(0)},
        {"id": "b", "title": "Board", "prompted_at": stamp(1)},
        {"id": "c", "title": "Old printer", "prompted_at": stamp(9)},
    ]
    groups = group_chats(chats, now=now)
    assert [label for label, _ in groups] == ["Today", "Yesterday", "Older"]
    only = group_chats(chats, "PRINTER", now=now)
    assert [c["id"] for _, items in only for c in items] == ["a", "c"]


def test_empty_mcp_list_leaves_no_hole(make_window) -> None:
    from agent_project.gui.form_helpers import fit_list
    from agent_project.gui.settings_dialog import SettingsDialog

    window = make_window()
    dialog = SettingsDialog(window._chat.settings)
    dialog._tabs.setCurrentIndex(1)
    dialog.show()
    dialog._mcp_list.clear()
    fit_list(dialog._mcp_list, "empty")
    QApplication.processEvents()
    page = dialog._mcp_name.parentWidget()
    help_bottom = dialog._mcp_help.mapTo(page, dialog._mcp_help.rect().bottomLeft())
    form_top = dialog._mcp_name.mapTo(page, dialog._mcp_name.rect().topLeft())
    layout = TOKENS.layout
    allowed = (
        TOKENS.spacing.lg
        + layout.list_row
        + 2 * layout.list_frame
        + 2 * TOKENS.spacing.md
    )
    assert form_top.y() - help_bottom.y() <= allowed
    assert dialog._mcp_list.count() == 1
    assert not dialog._mcp_error.isVisible()


def test_window_state_is_restored_after_restart(make_window) -> None:
    from agent_project.settings_store import load_ui

    first = make_window()
    first.show()
    first.resize(777, 666)
    QApplication.processEvents()
    first._rail.select_section("")
    first.close()
    assert load_ui()["chats_visible"] is False
    second = make_window()
    assert second._dock.isHidden()
    assert (second.width(), second.height()) == (777, 666)


def test_settings_dialog_save_reaches_disk(make_window) -> None:
    from agent_project.settings import copy_settings
    from agent_project.settings_store import settings_path

    window = make_window()
    settings = copy_settings(window._chat.settings)
    settings.max_tokens = 4242
    window._chat.set_settings(settings)
    assert '"max_tokens": 4242' in settings_path().read_text(encoding="utf-8")
