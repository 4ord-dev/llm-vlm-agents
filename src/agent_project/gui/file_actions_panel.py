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

PRIMARY_PROPERTY = "primary"


class FileActionsPanel(GlassPanel):
    """Same radius, shadow and margins as the composer. The window wires the actions."""

    line_numbers_toggled = Signal(bool)

    def __init__(self) -> None:
        super().__init__(
            TOKENS.radii.composer, shadow_px=TOKENS.layout.shadow_blur, strong=True
        )
        self.line_numbers_button = QPushButton(LABEL_LINE_NUMBERS)
        self.line_numbers_button.setObjectName(LINE_NUMBERS_BUTTON_NAME)
        self.line_numbers_button.setCheckable(True)
        self.line_numbers_button.setFixedHeight(TOKENS.layout.composer_button)
        self.line_numbers_button.toggled.connect(self._on_line_numbers)
        margin = TOKENS.spacing.md + TOKENS.layout.shadow_blur
        row = QHBoxLayout(self)
        row.setContentsMargins(margin, margin, margin, margin)
        row.setSpacing(TOKENS.spacing.xs)
        row.addWidget(self.line_numbers_button)
        row.addStretch(1)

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
