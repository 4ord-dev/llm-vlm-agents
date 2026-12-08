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

_SEPARATOR = " · "


class ModelPill(GlassPill):
    """Shows `provider · model ▾`. Its tooltip carries the last run's stats."""

    provider_chosen = Signal(str)
    test_requested = Signal()
    settings_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._provider = ""
        self._models: dict[str, str] = {}
        self.clicked.connect(self._popup)
        self.set_stats(GUI_STATS_IDLE)

    def set_model(self, provider: str, models: dict[str, str]) -> None:
        """Current provider plus the model configured for each provider."""
        self._provider = provider
        self._models = dict(models)
        model = self._models.get(provider) or GUI_NO_MODEL_LABEL
        label = GUI_PROVIDER_LABELS.get(provider, provider)
        self.setText(f"{label}{_SEPARATOR}{model} {GUI_PILL_ARROW}")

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
        self.build_menu().exec(self.mapToGlobal(self.rect().bottomLeft()))
