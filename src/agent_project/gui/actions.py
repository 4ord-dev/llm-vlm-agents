"""One registry of window actions, shared by the menu bar, the app menu and tests."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QMenu, QWidget

from agent_project.consts import (
    GUI_ACTION_ATTACH,
    GUI_ACTION_DELETE_CHAT,
    GUI_ACTION_EDIT_COPY,
    GUI_ACTION_EDIT_CUT,
    GUI_ACTION_EDIT_PASTE,
    GUI_ACTION_EDIT_SELECT_ALL,
    GUI_ACTION_EXPORT_JSON,
    GUI_ACTION_EXPORT_MARKDOWN,
    GUI_ACTION_LEAVE_WORKSPACE,
    GUI_ACTION_MCP,
    GUI_ACTION_MIC,
    GUI_ACTION_NEW_CHAT,
    GUI_ACTION_NEW_WORKSPACE,
    GUI_ACTION_OPEN_WORKSPACE,
    GUI_ACTION_PASTE_IMAGE,
    GUI_ACTION_RENAME_CHAT,
    GUI_ACTION_SEND,
    GUI_ACTION_SETTINGS,
    GUI_ACTION_STOP,
    GUI_ACTION_TOGGLE_CHATS,
    GUI_ACTION_USAGE_CSV,
    GUI_ACTION_USAGE_JSON,
    GUI_ATTACH_FILE_ACTION,
    GUI_ATTACH_PASTE_ACTION,
    GUI_DELETE_ACTION,
    GUI_EXPORT_JSON,
    GUI_EXPORT_MARKDOWN,
    GUI_EXPORT_USAGE_CSV,
    GUI_EXPORT_USAGE_JSON,
    GUI_MCP_START,
    GUI_MIC_TIP,
    GUI_RAIL_CHATS_TIP,
    GUI_RAIL_NEW_CHAT_TIP,
    GUI_RENAME_ACTION,
    GUI_SEND_LABEL,
    GUI_SETTINGS_ACTION,
    GUI_STOP_LABEL,
)
from agent_project.gui.popups import GlassMenu

# id -> (title, shortcut or None)
_SPECS: dict[str, tuple[str, QKeySequence.StandardKey | Qt.Key | None]] = {
    GUI_ACTION_NEW_CHAT: (
        GUI_RAIL_NEW_CHAT_TIP,
        QKeySequence.StandardKey.New,
    ),
    GUI_ACTION_RENAME_CHAT: (GUI_RENAME_ACTION, None),
    GUI_ACTION_DELETE_CHAT: (GUI_DELETE_ACTION, None),
    GUI_ACTION_TOGGLE_CHATS: (GUI_RAIL_CHATS_TIP, None),
    GUI_ACTION_ATTACH: (GUI_ATTACH_FILE_ACTION, None),
    GUI_ACTION_PASTE_IMAGE: (GUI_ATTACH_PASTE_ACTION, None),
    GUI_ACTION_MIC: (GUI_MIC_TIP, None),
    GUI_ACTION_SEND: (GUI_SEND_LABEL, None),
    GUI_ACTION_STOP: (GUI_STOP_LABEL, Qt.Key.Key_Escape),
    GUI_ACTION_SETTINGS: (
        GUI_SETTINGS_ACTION,
        QKeySequence.StandardKey.Preferences,
    ),
    GUI_ACTION_MCP: (GUI_MCP_START, None),
    GUI_ACTION_NEW_WORKSPACE: ("New workspace", None),
    GUI_ACTION_OPEN_WORKSPACE: ("Open workspace…", None),
    GUI_ACTION_LEAVE_WORKSPACE: ("Leave workspace", None),
    GUI_ACTION_EXPORT_MARKDOWN: (GUI_EXPORT_MARKDOWN, None),
    GUI_ACTION_EXPORT_JSON: (GUI_EXPORT_JSON, None),
    GUI_ACTION_USAGE_CSV: (GUI_EXPORT_USAGE_CSV, None),
    GUI_ACTION_USAGE_JSON: (GUI_EXPORT_USAGE_JSON, None),
    GUI_ACTION_EDIT_CUT: ("Cut", QKeySequence.StandardKey.Cut),
    GUI_ACTION_EDIT_COPY: ("Copy", QKeySequence.StandardKey.Copy),
    GUI_ACTION_EDIT_PASTE: ("Paste", QKeySequence.StandardKey.Paste),
    GUI_ACTION_EDIT_SELECT_ALL: (
        "Select all",
        QKeySequence.StandardKey.SelectAll,
    ),
}

ACTION_IDS = tuple(_SPECS)

_APP_LAYOUT = (
    (GUI_ACTION_NEW_CHAT, GUI_ACTION_RENAME_CHAT, GUI_ACTION_DELETE_CHAT),
    (GUI_ACTION_ATTACH, GUI_ACTION_PASTE_IMAGE, GUI_ACTION_MIC),
    (GUI_ACTION_NEW_WORKSPACE, GUI_ACTION_OPEN_WORKSPACE, GUI_ACTION_LEAVE_WORKSPACE),
    (GUI_ACTION_EXPORT_MARKDOWN, GUI_ACTION_EXPORT_JSON),
    (GUI_ACTION_MCP, GUI_ACTION_SETTINGS),
)
_EDIT_LAYOUT = (
    GUI_ACTION_EDIT_CUT,
    GUI_ACTION_EDIT_COPY,
    GUI_ACTION_EDIT_PASTE,
    GUI_ACTION_EDIT_SELECT_ALL,
)
WORKSPACE_ACTIONS = (
    GUI_ACTION_NEW_WORKSPACE,
    GUI_ACTION_OPEN_WORKSPACE,
    GUI_ACTION_LEAVE_WORKSPACE,
)
EXPORT_ACTIONS = (GUI_ACTION_EXPORT_MARKDOWN, GUI_ACTION_EXPORT_JSON)
USAGE_EXPORT_ACTIONS = (GUI_ACTION_USAGE_CSV, GUI_ACTION_USAGE_JSON)
_NO_ROLE = (GUI_ACTION_SETTINGS, GUI_ACTION_MCP)


def make_actions(
    owner: QWidget, handlers: dict[str, Callable[[], None]]
) -> dict[str, QAction]:
    """Create every action once. Shortcuts work window-wide without a visible menu."""
    actions: dict[str, QAction] = {}
    for action_id, (title, shortcut) in _SPECS.items():
        action = QAction(title, owner)
        action.setMenuRole(QAction.MenuRole.NoRole)
        if shortcut is not None:
            action.setShortcut(QKeySequence(shortcut))
            action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        action.triggered.connect(lambda _checked=False, key=action_id: handlers[key]())
        owner.addAction(action)
        actions[action_id] = action
    return actions


def fill_menu(
    menu: QMenu, actions: dict[str, QAction], voice_actions: list[QAction]
) -> None:
    """The full app menu: chats, attachments, workspaces, export, MCP, settings."""
    for index, group in enumerate(_APP_LAYOUT):
        if index:
            menu.addSeparator()
        for action_id in group:
            menu.addAction(actions[action_id])
        if group[0] == GUI_ACTION_ATTACH:
            for extra in voice_actions:
                menu.addAction(extra)


def fill_edit_menu(menu: QMenu, actions: dict[str, QAction]) -> None:
    for action_id in _EDIT_LAYOUT:
        menu.addAction(actions[action_id])


def subset_menu(
    parent: QWidget, actions: dict[str, QAction], ids: tuple[str, ...]
) -> QMenu:
    menu = GlassMenu(parent)
    for action_id in ids:
        menu.addAction(actions[action_id])
    return menu
