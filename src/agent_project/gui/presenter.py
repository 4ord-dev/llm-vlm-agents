"""Presenter mode pieces: bigger type, a step HUD and the "why" card."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from agent_project.consts import (
    MAX_MODEL_STEPS,
    MILESTONE_HUD_TEXT,
    MILESTONE_WHY_POINTS,
    MILESTONE_WHY_TITLE,
)
from agent_project.gui.theme import TOKENS, FontSizes


def scale_fonts(fonts: FontSizes, factor: float) -> FontSizes:
    """The same type scale, every size multiplied by `factor`."""
    return replace(
        fonts,
        tiny=round(fonts.tiny * factor),
        small=round(fonts.small * factor),
        body=round(fonts.body * factor),
        title=round(fonts.title * factor),
    )


class PresenterHud(QLabel):
    """A pill over the window: step, tokens and cost of the running turn."""

    def __init__(self, parent: QWidget, top: Callable[[], int]) -> None:
        super().__init__(parent)
        self._top = top
        self.setObjectName("presenter-hud")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def show_run(self, step: int, tokens: int, cost_usd: float) -> None:
        self.setText(
            MILESTONE_HUD_TEXT.format(
                step=step, limit=MAX_MODEL_STEPS, tokens=tokens, cost=cost_usd
            )
        )
        self.adjustSize()
        self.place()

    def place(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        margin = self.fontMetrics().height()
        self.move(parent.width() - self.width() - margin, self._top() + margin)
        self.raise_()


class WhyCard(QFrame):
    """The three reasons for a local desk agent, shown on the empty chat."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("why-card")
        title = QLabel(MILESTONE_WHY_TITLE)
        title.setObjectName("greeting-sub")
        self.setFixedWidth(TOKENS.layout.why_card_width)
        layout = QVBoxLayout(self)
        margin = TOKENS.spacing.md
        layout.setContentsMargins(margin, margin, margin, margin)
        layout.setSpacing(TOKENS.spacing.sm)
        layout.addWidget(title)
        for point in MILESTONE_WHY_POINTS:
            label = QLabel(f"\u2022 {point}")
            label.setWordWrap(True)
            layout.addWidget(label)
        self.hide()
