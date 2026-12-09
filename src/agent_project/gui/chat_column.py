"""The chat column: the body fills it, the top bar and composer float above."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, QRect, Signal
from PySide6.QtGui import QRegion
from PySide6.QtWidgets import QWidget

from agent_project.consts import GUI_COLUMN_STRETCH
from agent_project.gui import paint_debug
from agent_project.gui.edge_dissolve import EdgeDissolve
from agent_project.gui.theme import TOKENS

_STRETCH_SIDES = 2


class ChatColumn(QWidget):
    """Lays the three layers out by hand so messages scroll under the overlays."""

    resized = Signal(int)
    insets_changed = Signal(int, int)
    glass_changed = Signal(int, int)

    def __init__(self, body: QWidget, topbar: QWidget, composer: QWidget) -> None:
        super().__init__()
        self._body, self._topbar, self._composer = body, topbar, composer
        self._viewport: QWidget | None = None
        for child in (body, topbar, composer):
            child.setParent(self)
        composer.setMaximumWidth(
            TOKENS.layout.column_max_width + 2 * TOKENS.layout.shadow_blur
        )
        self.transparent_of: Callable[[], bool] = lambda: False
        self.solid_of: Callable[[], bool] = lambda: True
        self._dissolve_top = self._dissolve(at_top=True)
        self._dissolve_bottom = self._dissolve(at_top=False)
        for strip in (self._dissolve_top, self._dissolve_bottom):
            strip.setVisible(not paint_debug.no_edge())
        body.lower()
        self._dissolve_top.stackUnder(topbar)
        self._dissolve_bottom.stackUnder(composer)
        topbar.raise_()
        composer.raise_()
        composer.installEventFilter(self)

    def _dissolve(self, *, at_top: bool) -> EdgeDissolve:
        return EdgeDissolve(
            self,
            at_top=at_top,
            transparent_of=lambda: self.transparent_of(),
            solid_of=lambda: self.solid_of(),
        )

    def content_height(self) -> int:
        """Column height below the top bar: what the composer's cap is a share of."""
        return self.height() - self._topbar.height()

    def watch_viewport(self, viewport: QWidget) -> None:
        """The transcript viewport whose mask keeps text out of the overlays."""
        self._viewport = viewport
        viewport.installEventFilter(self)
        self.apply_masks()

    def apply_masks(self) -> None:
        """Glass: the viewport paints nothing under the top bar or the composer.

        The blur is rendered with IgnoreMask, so the glass still shows blurred text.
        Solid mode paints everything, so it has no mask.
        """
        viewport = self._viewport
        if viewport is None:
            return
        if self.solid_of():
            viewport.clearMask()
            return
        top_zone = QRect(0, 0, self.width(), self._topbar.height())
        glass = self._composer.glass_rect().toRect().translated(self._composer.pos())
        region = QRegion(viewport.rect())
        for zone in (top_zone, glass):
            origin = viewport.mapFrom(self, zone.topLeft())
            region -= QRegion(QRect(origin, zone.size()))
        viewport.setMask(region)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if watched is self._composer and event.type() == QEvent.Type.LayoutRequest:
            self.relayout()
        if watched is self._viewport and event.type() == QEvent.Type.Resize:
            self.apply_masks()
        return False

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        self.relayout()

    def relayout(self) -> None:
        width, height = self.width(), self.height()
        self._body.setGeometry(0, 0, width, height)
        top = self._topbar.height()
        self._topbar.setGeometry(0, 0, width, top)
        self._dissolve_top.setGeometry(0, 0, width, top + TOKENS.layout.edge_fade)
        self.resized.emit(self.content_height())
        share = width * GUI_COLUMN_STRETCH // (GUI_COLUMN_STRETCH + _STRETCH_SIDES)
        composer_width = min(self._composer.maximumWidth(), share)
        composer_height = self._composer.sizeHint().height()
        self._composer.setGeometry(
            (width - composer_width) // 2,
            height - composer_height,
            composer_width,
            composer_height,
        )
        shadow = TOKENS.layout.shadow_blur
        left = (width - composer_width) // 2 + shadow
        reach = composer_height + TOKENS.layout.edge_fade
        self._dissolve_bottom.setGeometry(0, height - reach, width, reach)
        self.glass_changed.emit(left, left + composer_width - 2 * shadow)
        self.insets_changed.emit(top, composer_height)
        self.apply_masks()
