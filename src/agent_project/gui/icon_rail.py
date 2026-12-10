"""Left icon rail: new chat, side-panel sections, workspaces, milestones, settings."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QLabel, QMenu, QVBoxLayout

from agent_project.consts import (
    GUI_RAIL_MCP_OFF_TIP,
    GUI_RAIL_MCP_ON_TIP,
    GUI_RAIL_MENU_TIP,
    GUI_RAIL_MILESTONES_TIP,
    GUI_RAIL_NEW_CHAT_TIP,
    GUI_RAIL_SETTINGS_TIP,
    GUI_RAIL_WORKSPACE_TIP,
    SECTION_CHATS,
    SECTION_MENU,
    SECTION_NONE,
)
from agent_project.gui.animated_button import AnimatedButton
from agent_project.gui.icons import set_button_icon
from agent_project.gui.panels import GlassPanel
from agent_project.gui.rail_sections import RailSection
from agent_project.gui.theme import TOKENS
from agent_project.settings import AppSettings

MILESTONES_SHORTCUT = "Ctrl+Alt+M"


def _button(
    icon_name: str, tip: str, *, checkable: bool = False, shortcut: str = ""
) -> AnimatedButton:
    button = AnimatedButton()
    set_button_icon(button, icon_name)
    button.setObjectName("icon-button")
    button.setToolTip(f"{tip}  {shortcut}" if shortcut else tip)
    button.setAccessibleName(tip)
    button.setCheckable(checkable)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


class IconRail(GlassPanel):
    """Section buttons are exclusive; clicking the open one collapses the panel."""

    new_chat = Signal()
    settings = Signal()
    milestones = Signal()
    section_changed = Signal(str)

    def __init__(
        self,
        workspace_menu: QMenu,
        app_menu: QMenu | None,
        sections: list[RailSection],
    ) -> None:
        super().__init__(TOKENS.radii.panel)
        self.setFixedWidth(TOKENS.layout.rail_width)
        self._sections = sorted(sections, key=lambda section: section.order)
        self._current = SECTION_CHATS
        self._buttons: dict[str, AnimatedButton] = {}
        self._shortcuts: dict[str, QShortcut] = {}
        self._new = _button("new-chat", GUI_RAIL_NEW_CHAT_TIP)
        self._workspaces = _button("workspace", GUI_RAIL_WORKSPACE_TIP)
        self._workspaces.setMenu(workspace_menu)
        self._milestones = _button(
            "milestones", GUI_RAIL_MILESTONES_TIP, shortcut=MILESTONES_SHORTCUT
        )
        self._settings = _button("settings", GUI_RAIL_SETTINGS_TIP)
        self._dot = QLabel()
        self._dot.setFixedSize(TOKENS.layout.dot, TOKENS.layout.dot)
        self._app_menu = None
        self._new.clicked.connect(self.new_chat)
        self._milestones.clicked.connect(self.milestones)
        self._settings.clicked.connect(self.settings)
        self._make_shortcut(MILESTONES_SHORTCUT, self._milestones.click)
        margin = TOKENS.spacing.sm
        layout = QVBoxLayout(self)
        self._margin = margin
        layout.setContentsMargins(margin, margin, margin, margin)
        layout.setSpacing(TOKENS.spacing.xs)
        centre = Qt.AlignmentFlag.AlignHCenter
        layout.addWidget(self._new, 0, centre)
        by_id = {section.id: section for section in self._sections}
        for section in self._sections:
            if section.id == SECTION_MENU:
                continue
            self._add_section(section, layout)
            if section.id == SECTION_CHATS:
                layout.addWidget(self._workspaces, 0, centre)
                if SECTION_MENU in by_id:
                    self._add_section(by_id[SECTION_MENU], layout)
                layout.addWidget(self._divider(), 0, centre)
        layout.addStretch(1)
        layout.addWidget(self._dot, 0, centre)
        layout.addWidget(self._milestones, 0, centre)
        layout.addWidget(self._settings, 0, centre)
        if app_menu is not None:
            self._app_menu = _button("more", GUI_RAIL_MENU_TIP)
            self._app_menu.setMenu(app_menu)
            layout.addWidget(self._app_menu, 0, centre)
        self.set_mcp_running(False)
        self._sync_buttons()

    def set_top_clearance(self, clearance: int) -> None:
        """Push the buttons down so they start below the traffic lights."""
        top = max(self._margin, clearance)
        self.layout().setContentsMargins(self._margin, top, self._margin, self._margin)

    def _divider(self) -> QFrame:
        line = QFrame()
        line.setObjectName("rail-divider")
        line.setFixedSize(TOKENS.layout.icon_size, TOKENS.layout.hairline)
        return line

    def _make_shortcut(self, keys: str, slot) -> None:
        shortcut = QShortcut(QKeySequence(keys), self)
        shortcut.activated.connect(slot)
        self._shortcuts[keys] = shortcut

    def _add_section(self, section: RailSection, layout: QVBoxLayout) -> None:
        button = _button(
            section.icon, section.tooltip, checkable=True, shortcut=section.shortcut
        )
        button.clicked.connect(lambda _c=False, sid=section.id: self._clicked(sid))
        self._buttons[section.id] = button
        self._make_shortcut(section.shortcut, button.click)
        layout.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)

    def _clicked(self, section_id: str) -> None:
        self.select_section(SECTION_NONE if section_id == self._current else section_id)

    def _sync_buttons(self) -> None:
        for section_id, button in self._buttons.items():
            button.setChecked(section_id == self._current)

    def section_ids(self) -> list[str]:
        return [section.id for section in self._sections]

    def section_button(self, section_id: str) -> AnimatedButton:
        return self._buttons[section_id]

    def has_shortcut(self, keys: str) -> bool:
        return keys in self._shortcuts

    def current_section(self) -> str:
        """The open section's id, or an empty string when the panel is collapsed."""
        return self._current

    def select_section(self, section_id: str) -> None:
        """Open a section, or collapse the panel with an empty id."""
        if section_id not in self._buttons and section_id != SECTION_NONE:
            return
        changed = section_id != self._current
        self._current = section_id
        self._sync_buttons()
        if changed:
            self.section_changed.emit(section_id)

    def set_features(self, settings: AppSettings) -> None:
        """Lock the icons of sections whose feature is off."""
        for section in self._sections:
            self._buttons[section.id].set_locked(not section.enabled(settings))

    def has_app_menu(self) -> bool:
        return self._app_menu is not None

    def set_mcp_running(self, running: bool) -> None:
        self._dot.setObjectName("dot-on" if running else "dot-off")
        self._dot.setToolTip(GUI_RAIL_MCP_ON_TIP if running else GUI_RAIL_MCP_OFF_TIP)
        self._dot.style().unpolish(self._dot)
        self._dot.style().polish(self._dot)
