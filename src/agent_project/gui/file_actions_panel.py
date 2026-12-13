"""Quick actions for the open file, in the glass block the composer leaves behind."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton

from agent_project.gui.panels import GlassPanel
from agent_project.gui.split_consts import LABEL_SYNC_SCROLL, SYNC_BUTTON_NAME
from agent_project.gui.theme import TOKENS
from agent_project.gui.viewer_consts import (
    LABEL_LINE_NUMBERS,
    LINE_NUMBERS_BUTTON_NAME,
)
from agent_project.gui.zoom_consts import (
    ACTUAL_BUTTON_NAME,
    FIT_BUTTON_NAME,
    LABEL_ACTUAL_SIZE,
    LABEL_FIT,
)

PRIMARY_PROPERTY = "primary"


class FileActionsPanel(GlassPanel):
    """Same radius, shadow and margins as the composer. The window wires the actions."""

    line_numbers_toggled = Signal(bool)
    fit_requested = Signal()
    actual_size_requested = Signal()
    sync_scroll_toggled = Signal(bool)

    def __init__(self) -> None:
        super().__init__(
            TOKENS.radii.composer, shadow_px=TOKENS.layout.shadow_blur, strong=True
        )
        self.line_numbers_button = QPushButton(LABEL_LINE_NUMBERS)
        self.line_numbers_button.setObjectName(LINE_NUMBERS_BUTTON_NAME)
        self.line_numbers_button.setCheckable(True)
        self.line_numbers_button.setFixedHeight(TOKENS.layout.composer_button)
        self.line_numbers_button.toggled.connect(self._on_line_numbers)
        self.fit_button = self._action_button(LABEL_FIT, FIT_BUTTON_NAME)
        self.fit_button.clicked.connect(self.fit_requested)
        self.actual_button = self._action_button(LABEL_ACTUAL_SIZE, ACTUAL_BUTTON_NAME)
        self.actual_button.clicked.connect(self.actual_size_requested)
        self.sync_button = QPushButton(LABEL_SYNC_SCROLL)
        self.sync_button.setObjectName(SYNC_BUTTON_NAME)
        self.sync_button.setCheckable(True)
        self.sync_button.setFixedHeight(TOKENS.layout.composer_button)
        self.sync_button.toggled.connect(self._on_sync_scroll)
        self.sync_button.setChecked(True)
        margin = TOKENS.spacing.md + TOKENS.layout.shadow_blur
        row = QHBoxLayout(self)
        row.setContentsMargins(margin, margin, margin, margin)
        row.setSpacing(TOKENS.spacing.xs)
        row.addWidget(self.fit_button)
        row.addWidget(self.actual_button)
        row.addWidget(self.line_numbers_button)
        row.addWidget(self.sync_button)
        row.addStretch(1)

    @staticmethod
    def _action_button(label: str, name: str) -> QPushButton:
        button = QPushButton(label)
        button.setObjectName(name)
        button.setFixedHeight(TOKENS.layout.composer_button)
        return button

    def show_tools(self, zoom: bool, line_numbers: bool, sync: bool = False) -> None:
        """Only the actions that fit the file on show."""
        self.fit_button.setVisible(zoom)
        self.actual_button.setVisible(zoom)
        self.line_numbers_button.setVisible(line_numbers)
        self.sync_button.setVisible(sync)

    def set_backdrop(self, backdrop) -> None:
        """The composer's blur and tint, so the two look like one family."""
        glass = TOKENS.glass
        super().set_backdrop(
            backdrop,
            glass.composer_backdrop_downscale,
            glass.composer_backdrop_passes,
            glass.composer_tint,
        )

    def _on_line_numbers(self, on: bool) -> None:
        self._mark(self.line_numbers_button, on)
        self.line_numbers_toggled.emit(on)

    def _on_sync_scroll(self, on: bool) -> None:
        self._mark(self.sync_button, on)
        self.sync_scroll_toggled.emit(on)

    @staticmethod
    def _mark(button: QPushButton, on: bool) -> None:
        """Accent fill while on; the style sheet reads the `primary` property."""
        button.setProperty(PRIMARY_PROPERTY, on)
        style = button.style()
        style.unpolish(button)
        style.polish(button)
