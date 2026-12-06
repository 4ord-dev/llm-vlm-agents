"""Left icon rail: new chat, chats panel, workspaces, settings, MCP dot, menu."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QMenu, QPushButton, QVBoxLayout

from agent_project.consts import (
    GUI_APP_MENU_GLYPH,
    GUI_CHATS_GLYPH,
    GUI_NEW_CHAT_GLYPH,
    GUI_RAIL_CHATS_TIP,
    GUI_RAIL_MCP_OFF_TIP,
    GUI_RAIL_MCP_ON_TIP,
    GUI_RAIL_MENU_TIP,
    GUI_RAIL_NEW_CHAT_TIP,
    GUI_RAIL_SETTINGS_TIP,
    GUI_RAIL_WORKSPACE_TIP,
    GUI_SETTINGS_GLYPH,
    GUI_WORKSPACE_GLYPH,
)
from agent_project.gui.panels import GlassPanel
from agent_project.gui.theme import TOKENS


def _button(glyph: str, tip: str, *, checkable: bool = False) -> QPushButton:
    button = QPushButton(glyph)
    button.setObjectName("icon-button")
    button.setToolTip(tip)
    button.setAccessibleName(tip)
    button.setCheckable(checkable)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


class IconRail(GlassPanel):
    new_chat = Signal()
    chats_toggled = Signal(bool)
    settings = Signal()

    def __init__(self, workspace_menu: QMenu, app_menu: QMenu | None) -> None:
        super().__init__(TOKENS.radii.panel)
        self.setFixedWidth(TOKENS.layout.rail_width)
        self._new = _button(GUI_NEW_CHAT_GLYPH, GUI_RAIL_NEW_CHAT_TIP)
        self._chats = _button(GUI_CHATS_GLYPH, GUI_RAIL_CHATS_TIP, checkable=True)
        self._chats.setChecked(True)
        self._workspaces = _button(GUI_WORKSPACE_GLYPH, GUI_RAIL_WORKSPACE_TIP)
        self._workspaces.setMenu(workspace_menu)
        self._settings = _button(GUI_SETTINGS_GLYPH, GUI_RAIL_SETTINGS_TIP)
        self._dot = QLabel()
        self._dot.setFixedSize(TOKENS.layout.dot, TOKENS.layout.dot)
        self._app_menu = None
        self._new.clicked.connect(self.new_chat)
        self._chats.toggled.connect(self.chats_toggled)
        self._settings.clicked.connect(self.settings)
        margin = TOKENS.spacing.sm
        layout = QVBoxLayout(self)
        layout.setContentsMargins(margin, margin, margin, margin)
        layout.setSpacing(TOKENS.spacing.xs)
        for button in (self._new, self._chats, self._workspaces):
            layout.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        layout.addWidget(self._dot, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self._settings, 0, Qt.AlignmentFlag.AlignHCenter)
        if app_menu is not None:
            self._app_menu = _button(GUI_APP_MENU_GLYPH, GUI_RAIL_MENU_TIP)
            self._app_menu.setMenu(app_menu)
            layout.addWidget(self._app_menu, 0, Qt.AlignmentFlag.AlignHCenter)
        self.set_mcp_running(False)

    def has_app_menu(self) -> bool:
        return self._app_menu is not None

    def set_mcp_running(self, running: bool) -> None:
        self._dot.setObjectName("dot-on" if running else "dot-off")
        self._dot.setToolTip(GUI_RAIL_MCP_ON_TIP if running else GUI_RAIL_MCP_OFF_TIP)
        self._dot.style().unpolish(self._dot)
        self._dot.style().polish(self._dot)

    def set_chats_checked(self, checked: bool) -> None:
        self._chats.setChecked(checked)
