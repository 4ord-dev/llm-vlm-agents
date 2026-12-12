"""The left side panel: one page per rail section, locked pages when off."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QStackedLayout, QVBoxLayout, QWidget

from agent_project.consts import GUI_PAGE_SWAP_MS, SECTION_CHATS
from agent_project.gui.motion import fade_in
from agent_project.gui.panels import GlassPanel
from agent_project.gui.rail_sections import LockedSection, RailSection
from agent_project.gui.theme import TOKENS
from agent_project.settings import AppSettings


class SideDock(GlassPanel):
    """A glass panel that shows the page of the selected rail section."""

    settings_requested = Signal()
    enable_requested = Signal(str)

    def __init__(self, sections: list[RailSection]) -> None:
        super().__init__(TOKENS.radii.panel)
        self.setFixedWidth(TOKENS.layout.list_panel_width)
        self._sections = {section.id: section for section in sections}
        margin = TOKENS.spacing.md
        outer = QVBoxLayout(self)
        outer.setContentsMargins(margin, margin, margin, 0)
        outer.setSpacing(0)
        self.title_label = QLabel()
        self.title_label.setObjectName("page-title")
        outer.addWidget(self.title_label)
        self._stack = QStackedLayout()
        self._stack.setContentsMargins(0, 0, 0, 0)
        outer.addLayout(self._stack, 1)
        self._pages: dict[str, QWidget] = {}
        self._locked: dict[str, LockedSection] = {}
        for section in sections:
            self._pages[section.id] = section.panel_factory()
            self._stack.addWidget(self._pages[section.id])
            locked = LockedSection(section.tooltip, section.id)
            locked.settings_requested.connect(self.settings_requested)
            locked.enable_requested.connect(self.enable_requested)
            self._locked[section.id] = locked
            self._stack.addWidget(locked)
        self._shown = ""

    def page(self, section_id: str) -> QWidget:
        return self._pages[section_id]

    def show_section(self, section_id: str, settings: AppSettings) -> None:
        """Switch to a section's page, or to its locked page when it is off."""
        self._shown = section_id
        self.title_label.setText(self._sections[section_id].tooltip)
        enabled = self._sections[section_id].enabled(settings)
        target = self._pages[section_id] if enabled else self._locked[section_id]
        if self._stack.currentWidget() is target:
            return
        self._stack.setCurrentWidget(target)
        if section_id != SECTION_CHATS:
            fade_in(target, GUI_PAGE_SWAP_MS)

    def refresh(self, settings: AppSettings) -> None:
        """Feature switches changed: show the right page for the open section."""
        if self._shown:
            self.show_section(self._shown, settings)
