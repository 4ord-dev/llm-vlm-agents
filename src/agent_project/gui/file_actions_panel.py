"""Quick actions for the open file, in the glass block the composer leaves behind."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton

from agent_project.gui.panels import GlassPanel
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
        margin = TOKENS.spacing.md + TOKENS.layout.shadow_blur
        row = QHBoxLayout(self)
        row.setContentsMargins(margin, margin, margin, margin)
        row.setSpacing(TOKENS.spacing.xs)
        row.addWidget(self.fit_button)
        row.addWidget(self.actual_button)
        row.addWidget(self.line_numbers_button)
        row.addStretch(1)

    @staticmethod
    def _action_button(label: str, name: str) -> QPushButton:
        button = QPushButton(label)
        button.setObjectName(name)
        button.setFixedHeight(TOKENS.layout.composer_button)
        return button

    def show_tools(self, zoom: bool, line_numbers: bool) -> None:
        """Only the actions that fit the file on show."""
        self.fit_button.setVisible(zoom)
        self.actual_button.setVisible(zoom)
        self.line_numbers_button.setVisible(line_numbers)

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
        """Accent fill while on; the style sheet reads the `primary` property."""
        self.line_numbers_button.setProperty(PRIMARY_PROPERTY, on)
        style = self.line_numbers_button.style()
        style.unpolish(self.line_numbers_button)
        style.polish(self.line_numbers_button)
        self.line_numbers_toggled.emit(on)
