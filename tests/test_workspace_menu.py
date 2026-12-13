"""Workspace lives in the app menu; the left rail has only the Files folder."""

from __future__ import annotations

from PySide6.QtWidgets import QAbstractButton, QDialog

from agent_project.consts import (
    GUI_ACTION_NEW_WORKSPACE,
    GUI_RAIL_FILES_TIP,
    SECTION_FILES,
)
from agent_project.gui.app import WorkspaceWizard

NEW_WORKSPACE_TITLE = "New workspace"
OLD_TIP = "Workspaces"


def test_app_menu_keeps_new_workspace_and_it_runs_the_handler(
    make_window, monkeypatch
) -> None:
    opened: list[bool] = []

    def refuse(self) -> int:
        opened.append(True)
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(WorkspaceWizard, "exec", refuse)
    window = make_window()
    menu = window._app_menu()
    titles = [action.text() for action in menu.actions()]
    assert NEW_WORKSPACE_TITLE in titles
    window.actions_by_id[GUI_ACTION_NEW_WORKSPACE].trigger()
    assert opened == [True]
    menu.deleteLater()


def test_rail_has_no_workspaces_button_and_the_folder_is_files(make_window) -> None:
    window = make_window()
    buttons = window._rail.findChildren(QAbstractButton)
    for button in buttons:
        assert button.accessibleName() != OLD_TIP
        assert OLD_TIP not in button.toolTip()
    folder = window._rail.section_button(SECTION_FILES)
    assert folder.accessibleName() == GUI_RAIL_FILES_TIP
    assert folder.toolTip().startswith(GUI_RAIL_FILES_TIP)
    assert folder.menu() is None
