"""Top-centre pill: current provider and model, with a menu to switch."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QMenu

from agent_project.consts import (
    GUI_NO_MODEL_LABEL,
    GUI_PILL_ARROW,
    GUI_PILL_SETTINGS,
    GUI_PILL_TEST,
    GUI_PROVIDER_LABELS,
    GUI_STATS_IDLE,
    PROVIDERS,
)
from agent_project.gui.glass_pill import GlassPill
from agent_project.gui.popups import GlassMenu
from agent_project.gui.viewer_consts import MODIFIED_DOT

_SEPARATOR = " · "


class ModelPill(GlassPill):
    """Shows `provider · model ▾`, or the open file's name while a file is open.

    Its tooltip carries the last run's stats.
    """

    provider_chosen = Signal(str)
    test_requested = Signal()
    settings_requested = Signal()
    file_menu_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._provider = ""
        self._models: dict[str, str] = {}
        self._file_name = ""
        self._file_modified = False
        self.clicked.connect(self._popup)
        self.set_stats(GUI_STATS_IDLE)

    def set_model(self, provider: str, models: dict[str, str]) -> None:
        """Current provider plus the model configured for each provider."""
        self._provider = provider
        self._models = dict(models)
        if self._file_name:
            return
        model = self._models.get(provider) or GUI_NO_MODEL_LABEL
        label = GUI_PROVIDER_LABELS.get(provider, provider)
        self.setText(f"{label}{_SEPARATOR}{model} {GUI_PILL_ARROW}")

    def show_file(self, name: str) -> None:
        """Show a file name; a click asks for the file menu, not the model menu."""
        self._file_name = name
        self._file_modified = False
        self.setText(name)

    def set_file_modified(self, modified: bool) -> None:
        """A dot after the file name while there are unsaved edits."""
        self._file_modified = modified
        if self._file_name:
            self.setText(self._file_label())

    def _file_label(self) -> str:
        if self._file_modified:
            return f"{self._file_name} {MODIFIED_DOT}"
        return self._file_name

    def show_model(self) -> None:
        """Back to the provider and model."""
        self._file_name = ""
        self._file_modified = False
        self.set_model(self._provider, self._models)

    def set_stats(self, text: str) -> None:
        self.setToolTip(text)

    def build_menu(self) -> QMenu:
        menu = GlassMenu(self)
        group = QActionGroup(menu)
        for provider in PROVIDERS:
            model = self._models.get(provider) or GUI_NO_MODEL_LABEL
            label = GUI_PROVIDER_LABELS[provider]
            action = QAction(f"{label}{_SEPARATOR}{model}", group)
            action.setCheckable(True)
            action.setChecked(provider == self._provider)
            action.triggered.connect(
                lambda _checked=False, name=provider: self.provider_chosen.emit(name)
            )
            menu.addAction(action)
        menu.addSeparator()
        menu.addAction(GUI_PILL_TEST, self.test_requested.emit)
        menu.addAction(GUI_PILL_SETTINGS, self.settings_requested.emit)
        return menu

    def _popup(self) -> None:
        if self._file_name:
            self.file_menu_requested.emit()
            return
        self.build_menu().exec(self.mapToGlobal(self.rect().bottomLeft()))
