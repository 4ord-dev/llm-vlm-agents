"""Step-by-step help for starting the companion on macOS, Windows or Linux."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from agent_project.consts import (
    COMPANION_AUTOSTART_NOTES,
    COMPANION_FILES_UNIX,
    COMPANION_FILES_WINDOWS,
    COMPANION_INSTALL_SERVICE_UNIX,
    COMPANION_INSTALL_SERVICE_WINDOWS,
    COMPANION_INSTALL_UV_UNIX,
    COMPANION_INSTALL_UV_WINDOWS,
    COMPANION_LAUNCH_COMMAND,
    COMPANION_LAUNCH_COMMAND_WINDOWS,
    COMPANION_OS_LINUX,
    COMPANION_OS_MACOS,
    COMPANION_OS_WINDOWS,
    COMPANION_SERIAL_HELP,
    COMPANION_SHOW_CODE_UNIX,
    COMPANION_SHOW_CODE_WINDOWS,
    COMPANION_STEP_AUTOSTART,
    COMPANION_STEP_FIREWALL,
    COMPANION_STEP_INSTALL,
    COMPANION_STEP_LOCAL_NETWORK,
    COMPANION_STEP_PAIR,
    COMPANION_STEP_RUN,
    COMPANION_STEP_SHOW_CODE,
    COMPANION_STEP_TUI,
    COMPANION_TUI_UNIX,
    COMPANION_TUI_WINDOWS,
    GUI_COPY_ACTION,
)
from agent_project.gui.theme import TOKENS

_FILES_STEP_PREFIX = "2. "

# Per system: the install command, the files text, the run command, extra notes.
_PLANS = {
    COMPANION_OS_MACOS: (
        COMPANION_INSTALL_UV_UNIX,
        COMPANION_FILES_UNIX,
        COMPANION_LAUNCH_COMMAND,
        (COMPANION_STEP_LOCAL_NETWORK,),
    ),
    COMPANION_OS_WINDOWS: (
        COMPANION_INSTALL_UV_WINDOWS,
        COMPANION_FILES_WINDOWS,
        COMPANION_LAUNCH_COMMAND_WINDOWS,
        (),
    ),
    COMPANION_OS_LINUX: (
        COMPANION_INSTALL_UV_UNIX,
        COMPANION_FILES_UNIX,
        COMPANION_LAUNCH_COMMAND,
        (),
    ),
}
SYSTEMS = tuple(_PLANS)


def commands_for(system: str) -> tuple[str, str]:
    """(install uv, start the companion) for one system, ready to paste."""
    install, _files, run, _notes = _PLANS[system]
    return install, run


def tui_command_for(system: str) -> str:
    """The command that opens the companion settings window."""
    if system == COMPANION_OS_WINDOWS:
        return COMPANION_TUI_WINDOWS
    return COMPANION_TUI_UNIX


def service_commands_for(system: str) -> tuple[str, str]:
    """(install-service, show-code) for one system, ready to paste."""
    if system == COMPANION_OS_WINDOWS:
        return COMPANION_INSTALL_SERVICE_WINDOWS, COMPANION_SHOW_CODE_WINDOWS
    return COMPANION_INSTALL_SERVICE_UNIX, COMPANION_SHOW_CODE_UNIX


def current_system() -> str:
    """The tab to show first: this computer's own system."""
    if sys.platform == "darwin":
        return COMPANION_OS_MACOS
    if sys.platform == "win32":
        return COMPANION_OS_WINDOWS
    return COMPANION_OS_LINUX


class CompanionHelp(QWidget):
    """Numbered steps with a Copy button beside every command."""

    def __init__(self) -> None:
        super().__init__()
        self.tabs = QTabWidget()
        self.tabs.tabBar().setUsesScrollButtons(True)
        self.tabs.tabBar().setExpanding(False)
        self.copy_buttons: dict[str, list[QPushButton]] = {}
        for system in SYSTEMS:
            self.tabs.addTab(self._page(system), system)
        self.tabs.setCurrentIndex(SYSTEMS.index(current_system()))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.tabs)

    def _page(self, system: str) -> QWidget:
        install, files, run, notes = _PLANS[system]
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(TOKENS.spacing.sm)
        layout.addWidget(_text(COMPANION_STEP_INSTALL))
        self._command_row(layout, system, install)
        layout.addWidget(_text(_FILES_STEP_PREFIX + files))
        layout.addWidget(_text(COMPANION_STEP_RUN))
        self._command_row(layout, system, run)
        layout.addWidget(_text(COMPANION_STEP_FIREWALL))
        layout.addWidget(_text(COMPANION_STEP_PAIR))
        for note in notes:
            layout.addWidget(_text(note))
        install_service, show_code = service_commands_for(system)
        layout.addWidget(_text(COMPANION_STEP_TUI))
        self._command_row(layout, system, tui_command_for(system))
        layout.addWidget(_text(COMPANION_STEP_AUTOSTART))
        self._command_row(layout, system, install_service)
        layout.addWidget(_text(COMPANION_AUTOSTART_NOTES[system]))
        layout.addWidget(_text(COMPANION_STEP_SHOW_CODE))
        self._command_row(layout, system, show_code)
        layout.addWidget(_text(COMPANION_SERIAL_HELP))
        layout.addStretch(1)
        return page

    def _command_row(self, layout: QVBoxLayout, system: str, command: str) -> None:
        field = QLineEdit(command)
        field.setReadOnly(True)
        field.setCursorPosition(0)
        copy = QPushButton(GUI_COPY_ACTION)
        copy.clicked.connect(lambda: QApplication.clipboard().setText(command))
        self.copy_buttons.setdefault(system, []).append(copy)
        row = QHBoxLayout()
        row.addWidget(field, 1)
        row.addWidget(copy)
        layout.addLayout(row)


def _text(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    return label
