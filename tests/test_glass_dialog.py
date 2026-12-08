"""Dialogs and wizards take part in the glass look; offscreen they stay painted."""

from __future__ import annotations

from PySide6.QtCore import Qt
from test_glass_status import FakeGlassLibrary

from agent_project.consts import GLASS_PROPERTY
from agent_project.gui import glass
from agent_project.gui.confirm_dialog import ConfirmDialog
from agent_project.gui.settings_dialog import SettingsDialog
from agent_project.gui.wizard import WorkspaceWizard


def _fake_native(monkeypatch, library) -> None:
    monkeypatch.setattr(glass, "_cocoa_allowed", lambda _setting: "")
    monkeypatch.setattr(glass, "_load_library", lambda: library)


def test_dialogs_prepare_and_activate_the_library(qapp, monkeypatch) -> None:
    library = FakeGlassLibrary()
    _fake_native(monkeypatch, library)
    dialog = ConfirmDialog("write", "a.txt", "goal")
    assert library.prepared == 0
    assert not dialog.isVisible()
    assert dialog.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    assert dialog.property(GLASS_PROPERTY) is True
    dialog.show()
    assert library.prepared == 1
    assert dialog in library.applied
    dialog.close()


def test_failed_attach_restores_the_painted_look(qapp, monkeypatch) -> None:
    _fake_native(monkeypatch, FakeGlassLibrary(applies=False))
    dialog = ConfirmDialog("write", "a.txt", "goal")
    dialog.show()
    assert dialog.property(GLASS_PROPERTY) is False
    dialog.close()


def test_offscreen_dialogs_never_call_native_glass(make_window) -> None:
    for dialog in (
        ConfirmDialog("write", "a.txt", "goal"),
        SettingsDialog(make_window()._chat.settings),
        WorkspaceWizard(),
    ):
        dialog.show()
        assert not dialog.property(GLASS_PROPERTY)
        dialog.close()
