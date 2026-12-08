"""Dialogs and wizards that share the window's Liquid Glass look."""

from __future__ import annotations

from PySide6.QtWidgets import QDialog, QWidget, QWizard

from agent_project.consts import GLASS_PROPERTY, TRANSLUCENCY_AUTO
from agent_project.gui.glass import GlassController
from agent_project.gui.theme import TOKENS, native_alpha


class DialogGlass:
    """Glass for one dialog window: prepare before show, activate after."""

    def __init__(
        self, window: QWidget, translucency: str, intensity: int | None = None
    ) -> None:
        self._window = window
        self._controller = GlassController(translucency)
        self._intensity = TOKENS.glass.maximum if intensity is None else intensity
        self._started = False
        self._controller.prepare(window)
        self._mark(self._controller.wanted)

    def _mark(self, active: bool) -> None:
        """The QSS turns the gradient off only while real glass is behind it."""
        self._window.setProperty(GLASS_PROPERTY, active)
        style = self._window.style()
        style.unpolish(self._window)
        style.polish(self._window)

    def shown(self) -> None:
        """Call from showEvent: apply glass once the native window exists."""
        if self._started:
            return
        self._started = True
        self._controller.activate(self._window, TOKENS.radii.window)
        self._controller.set_alpha(self._window, native_alpha(self._intensity))
        self._mark(self._controller.window_active)


class GlassDialog(QDialog):
    """A QDialog with glass behind it where the platform allows."""

    def __init__(
        self,
        parent: QWidget | None = None,
        translucency: str = TRANSLUCENCY_AUTO,
        intensity: int | None = None,
    ) -> None:
        super().__init__(parent)
        self._glass = DialogGlass(self, translucency, intensity)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        self._glass.shown()


class GlassWizard(QWizard):
    """A QWizard with glass behind it where the platform allows."""

    def __init__(
        self,
        parent: QWidget | None = None,
        translucency: str = TRANSLUCENCY_AUTO,
        intensity: int | None = None,
    ) -> None:
        super().__init__(parent)
        self._glass = DialogGlass(self, translucency, intensity)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        self._glass.shown()
