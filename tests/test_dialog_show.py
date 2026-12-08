"""Dialogs must not appear before they are opened, then come to the front."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication, QDialog, QLineEdit

from agent_project.gui.settings_dialog import SettingsDialog

_SETTLE = 8


def _settle() -> None:
    for _ in range(_SETTLE):
        QApplication.processEvents()


def test_settings_is_hidden_after_construction(make_window) -> None:
    window = make_window()
    window.show()
    dialog = SettingsDialog(window._chat.settings, window)
    assert not dialog.isVisible()


def test_settings_becomes_active_with_focus_inside(make_window) -> None:
    window = make_window()
    window.show()
    dialog = SettingsDialog(window._chat.settings, window)
    dialog.open()
    _settle()
    assert dialog.isVisible()
    assert QApplication.activeWindow() is dialog
    focus = dialog.focusWidget()
    assert focus is not None and dialog.isAncestorOf(focus)
    dialog.done(QDialog.DialogCode.Rejected)


def test_dialog_fade_never_resizes_the_window(make_window) -> None:
    window = make_window()
    window.show()
    dialog = SettingsDialog(window._chat.settings, window)
    sizes: list[tuple[int, int]] = []
    dialog.resizeEvent = lambda event: sizes.append(
        (event.size().width(), event.size().height())
    )  # type: ignore[method-assign]
    dialog.open()
    _settle()
    assert len(set(sizes)) <= 1
    dialog.done(QDialog.DialogCode.Rejected)


def test_settings_inputs_are_present(make_window) -> None:
    window = make_window()
    dialog = SettingsDialog(window._chat.settings, window)
    assert dialog.findChildren(QLineEdit)
