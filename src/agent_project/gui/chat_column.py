"""The chat column: the body fills it, the top bar and composer float above.

The top bar and composer are children of the window, not of the column. The
column keeps them placed over itself.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QRect, Signal
from PySide6.QtWidgets import QWidget

from agent_project.consts import GUI_COLUMN_STRETCH
from agent_project.gui.theme import TOKENS

_STRETCH_SIDES = 2


class ChatColumn(QWidget):
    """Lays the three layers out by hand so messages scroll under the overlays."""

    resized = Signal(int)
    insets_changed = Signal(int, int)
    glass_changed = Signal(int, int)

    def __init__(
        self,
        body: QWidget,
        topbar: QWidget,
        composer: QWidget,
        actions: QWidget | None = None,
    ) -> None:
        super().__init__()
        self._body, self._topbar, self._composer = body, topbar, composer
        self._actions = actions
        self._top_rect = QRect()
        self._composer_rect = QRect()
        self._actions_rect = QRect()
        body.setParent(self)
        body.lower()
        composer.setMaximumWidth(
            TOKENS.layout.column_max_width + 2 * TOKENS.layout.shadow_blur
        )
        composer.installEventFilter(self)

    def adopt_controls(self, window: QWidget) -> None:
        """Parent the top bar and composer to the window (they stay over the column)."""
        for control in (self._topbar, self._composer):
            control.setParent(window)
            control.show()
        if self._actions is not None:
            self._actions.setParent(window)
            self._actions.hide()
        self.relayout()

    def content_height(self) -> int:
        """Column height below the top bar: what the composer's cap is a share of."""
        return self.height() - self._topbar.height()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if watched is self._composer and event.type() == QEvent.Type.LayoutRequest:
            self.relayout()
        return False

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        self.relayout()

    def moveEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().moveEvent(event)
        self._place_controls()

    def _place_controls(self) -> None:
        """Put the window-level controls over the column; no signals, cheap."""
        origin = self.pos()
        self._topbar.setGeometry(self._top_rect.translated(origin))
        self._composer.setGeometry(self._composer_rect.translated(origin))
        if self._actions is not None:
            self._actions.setGeometry(self._actions_rect.translated(origin))

    def relayout(self) -> None:
        width, height = self.width(), self.height()
        self._body.setGeometry(0, 0, width, height)
        top = self._topbar.height()
        self._top_rect = QRect(0, 0, width, top)
        self.resized.emit(self.content_height())
        share = width * GUI_COLUMN_STRETCH // (GUI_COLUMN_STRETCH + _STRETCH_SIDES)
        composer_width = min(self._composer.maximumWidth(), share)
        composer_height = self._composer.sizeHint().height()
        self._composer_rect = QRect(
            (width - composer_width) // 2,
            height - composer_height,
            composer_width,
            composer_height,
        )
        self._actions_rect = self._over_composer(composer_width)
        self._place_controls()
        shadow = TOKENS.layout.shadow_blur
        left = (width - composer_width) // 2 + shadow
        self.glass_changed.emit(left, left + composer_width - 2 * shadow)
        self.insets_changed.emit(top, composer_height)

    def _over_composer(self, width: int) -> QRect:
        """The file actions stand in the composer's column, at its bottom edge."""
        if self._actions is None:
            return QRect()
        height = self._actions.sizeHint().height()
        return QRect((self.width() - width) // 2, self.height() - height, width, height)
