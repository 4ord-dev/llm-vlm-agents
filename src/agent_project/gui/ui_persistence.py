"""Window state that survives a restart: size, panels, voice, workspace, desk MCP."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QByteArray, QRect
from PySide6.QtGui import QGuiApplication

from agent_project.consts import (
    SECTION_NONE,
    WINDOW_STRIP_MIN_HEIGHT_PX,
    WINDOW_STRIP_MIN_WIDTH_PX,
)
from agent_project.gui.split_consts import SPLIT_DEFAULT_RATIO
from agent_project.mcp_service import desk_service
from agent_project.settings_store import load_ui, save_ui

UI_GEOMETRY = "geometry"
UI_CHATS_VISIBLE = "chats_visible"
UI_RAIL_SECTION = "rail_section"
UI_SPEAK = "speak"
UI_WORKSPACE = "workspace_file"
UI_DESK_MCP = "desk_mcp"
UI_USAGE_PERIOD = "usage_period"
UI_FILES_EXPANDED = "files_expanded"
UI_FILES_SELECTED = "files_selected"
UI_FILES_HIDDEN = "files_show_hidden"
UI_LINE_NUMBERS = "line_numbers"
UI_SPLIT_RATIO = "split_ratio"
UI_SYNC_SCROLL = "sync_scroll"


def clamp_to_screens(rect: QRect, screens: list[QRect]) -> QRect:
    """Keep the window's title strip on a screen. `screens` are available areas.

    A rect whose top-left strip is inside one screen stays as it is. Otherwise it
    is shrunk to the screen it overlaps most and moved inside it, or centred on
    the first (primary) screen when it overlaps none.
    """
    if not screens:
        return rect
    strip = QRect(
        rect.topLeft(),
        rect.size().boundedTo(
            QRect(0, 0, WINDOW_STRIP_MIN_WIDTH_PX, WINDOW_STRIP_MIN_HEIGHT_PX).size()
        ),
    )
    if any(screen.contains(strip) for screen in screens):
        return rect
    screen = max(screens, key=lambda item: _area(item.intersected(rect)))
    overlaps = _area(screen.intersected(rect)) > 0
    if not overlaps:
        screen = screens[0]
    size = rect.size().boundedTo(screen.size())
    placed = QRect(rect.topLeft(), size)
    if not overlaps:
        placed.moveCenter(screen.center())
    last_left = screen.right() + 1 - size.width()
    last_top = screen.bottom() + 1 - size.height()
    placed.moveLeft(max(screen.left(), min(placed.left(), last_left)))
    placed.moveTop(max(screen.top(), min(placed.top(), last_top)))
    return placed


def _area(rect: QRect) -> int:
    return max(rect.width(), 0) * max(rect.height(), 0)


class UiPersistence:
    """Mixin for AgenticWindow: collect, save and restore the UI state."""

    _workspace_file: Path | None = None
    _line_numbers_on = False
    _split_ratio = SPLIT_DEFAULT_RATIO
    _sync_scroll_on = True

    def _ui_snapshot(self) -> dict[str, Any]:
        geometry = bytes(self.saveGeometry().toBase64().data()).decode("ascii")
        return {
            UI_GEOMETRY: geometry,
            UI_CHATS_VISIBLE: self._rail.current_section() != SECTION_NONE,
            UI_RAIL_SECTION: self._rail.current_section(),
            UI_SPEAK: self._voice.speak_action.isChecked(),
            UI_WORKSPACE: str(self._workspace_file) if self._workspace_file else "",
            UI_DESK_MCP: desk_service().running(),
            UI_USAGE_PERIOD: self._usage.period(),
            UI_FILES_EXPANDED: self._files_panel.expanded_paths(),
            UI_FILES_SELECTED: self._files_panel.selected_path(),
            UI_FILES_HIDDEN: self._files_panel.show_hidden(),
            UI_LINE_NUMBERS: self._line_numbers_on,
            UI_SPLIT_RATIO: self._split_ratio,
            UI_SYNC_SCROLL: self._sync_scroll_on,
        }

    def _save_ui(self) -> None:
        save_ui(self._ui_snapshot(), self._chat.settings)

    def _clamp_to_screens(self) -> None:
        areas = [screen.availableGeometry() for screen in QGuiApplication.screens()]
        frame = self.frameGeometry()
        fitted = clamp_to_screens(frame, areas)
        if fitted != frame:
            self.setGeometry(fitted)

    def _restore_ui(self) -> None:
        ui = load_ui()
        geometry = ui.get(UI_GEOMETRY)
        if isinstance(geometry, str) and geometry:
            self.restoreGeometry(QByteArray.fromBase64(geometry.encode("ascii")))
            self._clamp_to_screens()
        section = ui.get(UI_RAIL_SECTION)
        if isinstance(section, str):
            self._rail.select_section(section)
        elif ui.get(UI_CHATS_VISIBLE) is False:
            self._rail.select_section(SECTION_NONE)
        self._restore_files(ui)
        if ui.get(UI_LINE_NUMBERS) is True:
            self._actions_panel.line_numbers_button.setChecked(True)
        self._restore_split(ui)
        period = ui.get(UI_USAGE_PERIOD)
        if isinstance(period, str):
            self._usage.set_period(period)
        if ui.get(UI_SPEAK) is True:
            self._voice.speak_action.setChecked(True)
        workspace = ui.get(UI_WORKSPACE)
        if isinstance(workspace, str) and workspace and Path(workspace).is_file():
            self._load_workspace(Path(workspace))
        if ui.get(UI_DESK_MCP) is True and not desk_service().running():
            desk_service().start()
            self._refresh_mcp()

    def _restore_split(self, ui: dict[str, Any]) -> None:
        ratio = ui.get(UI_SPLIT_RATIO)
        if isinstance(ratio, float) and 0.0 < ratio < 1.0:
            self._split_ratio = ratio
            self._viewer_page.set_split_ratio(ratio)
        if ui.get(UI_SYNC_SCROLL) is False:
            self._actions_panel.sync_button.setChecked(False)

    def _restore_files(self, ui: dict[str, Any]) -> None:
        if ui.get(UI_FILES_HIDDEN) is True:
            self._files_panel.set_show_hidden(True)
        expanded = ui.get(UI_FILES_EXPANDED)
        selected = ui.get(UI_FILES_SELECTED)
        if not isinstance(expanded, list) or not isinstance(selected, str):
            return
        paths = [item for item in expanded if isinstance(item, str)]
        if paths or selected:
            self._files_panel.restore(paths, selected)
