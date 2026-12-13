"""The rail's side-panel sections as data: icon, panel, order, feature switch."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from agent_project.consts import (
    GUI_FILES_SHORTCUT,
    GUI_LOCKED_BUTTON,
    GUI_LOCKED_ENABLE,
    GUI_LOCKED_HINT,
    GUI_RAIL_BLUETOOTH_TIP,
    GUI_RAIL_CHATS_TIP,
    GUI_RAIL_DEVICES_TIP,
    GUI_RAIL_MENU_SECTION_TIP,
    GUI_RAIL_PORTS_TIP,
    GUI_RAIL_WORKSPACE_TIP,
    GUI_SECTION_EMPTY,
    SECTION_BLUETOOTH,
    SECTION_CHATS,
    SECTION_DEVICES,
    SECTION_FILES,
    SECTION_MENU,
    SECTION_PORTS,
)
from agent_project.gui.theme import TOKENS
from agent_project.settings import AppSettings


@dataclass(frozen=True)
class RailSection:
    """One icon on the rail and the side panel it opens."""

    id: str
    icon: str
    tooltip: str
    order: int
    shortcut: str
    panel_factory: Callable[[], QWidget]
    enabled: Callable[[AppSettings], bool]


class EmptySection(QWidget):
    """A panel with a title and one line; a stand-in until its feature has data."""

    def __init__(self, title: str) -> None:
        super().__init__()
        note = QLabel(GUI_SECTION_EMPTY)
        note.setObjectName("hint")
        layout = QVBoxLayout(self)
        margin = TOKENS.spacing.md
        layout.setContentsMargins(margin, margin, margin, margin)
        layout.addWidget(note)
        layout.addStretch(1)


class LockedSection(QWidget):
    """Shown when a feature is off: how to turn it on."""

    settings_requested = Signal()
    enable_requested = Signal(str)

    def __init__(self, title: str, section_id: str = "") -> None:
        super().__init__()
        enable = QPushButton(GUI_LOCKED_ENABLE)
        enable.setObjectName("primary")
        enable.clicked.connect(lambda _c=False: self.enable_requested.emit(section_id))
        self.enable_button = enable
        hint = QLabel(GUI_LOCKED_HINT)
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        button = QPushButton(GUI_LOCKED_BUTTON)
        button.clicked.connect(self.settings_requested)
        layout = QVBoxLayout(self)
        margin = TOKENS.spacing.md
        layout.setContentsMargins(margin, margin, margin, margin)
        layout.setSpacing(TOKENS.spacing.md)
        layout.addWidget(hint)
        layout.addWidget(enable, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(1)


def build_sections(
    chats_panel: QWidget,
    devices_panel: QWidget | None = None,
    ports_panel: QWidget | None = None,
    bluetooth_panel: QWidget | None = None,
    menu_panel: QWidget | None = None,
    files_panel: QWidget | None = None,
) -> list[RailSection]:
    """The default sections, in rail order. Chats is always on."""
    return [
        RailSection(
            SECTION_CHATS,
            "chats",
            GUI_RAIL_CHATS_TIP,
            0,
            "Ctrl+Alt+1",
            lambda: chats_panel,
            lambda _settings: True,
        ),
        RailSection(
            SECTION_DEVICES,
            "devices",
            GUI_RAIL_DEVICES_TIP,
            1,
            "Ctrl+Alt+2",
            lambda: devices_panel or EmptySection(GUI_RAIL_DEVICES_TIP),
            lambda settings: settings.feature_devices,
        ),
        RailSection(
            SECTION_PORTS,
            "ports",
            GUI_RAIL_PORTS_TIP,
            2,
            "Ctrl+Alt+3",
            lambda: ports_panel or EmptySection(GUI_RAIL_PORTS_TIP),
            lambda settings: settings.feature_ports,
        ),
        RailSection(
            SECTION_BLUETOOTH,
            "bluetooth",
            GUI_RAIL_BLUETOOTH_TIP,
            3,
            "Ctrl+Alt+4",
            lambda: bluetooth_panel or EmptySection(GUI_RAIL_BLUETOOTH_TIP),
            lambda settings: settings.feature_bluetooth,
        ),
        RailSection(
            SECTION_MENU,
            "usage",
            GUI_RAIL_MENU_SECTION_TIP,
            4,
            "Ctrl+Alt+5",
            lambda: menu_panel or EmptySection(GUI_RAIL_MENU_SECTION_TIP),
            lambda _settings: True,
        ),
        RailSection(
            SECTION_FILES,
            "workspace",
            GUI_RAIL_WORKSPACE_TIP,
            5,
            GUI_FILES_SHORTCUT,
            lambda: files_panel or EmptySection(GUI_RAIL_WORKSPACE_TIP),
            lambda _settings: True,
        ),
    ]
