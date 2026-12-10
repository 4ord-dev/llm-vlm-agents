"""Window state that survives a restart: size, panels, voice, workspace, desk MCP."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QByteArray

from agent_project.consts import SECTION_NONE
from agent_project.mcp_service import desk_service
from agent_project.settings_store import load_ui, save_ui

UI_GEOMETRY = "geometry"
UI_CHATS_VISIBLE = "chats_visible"
UI_RAIL_SECTION = "rail_section"
UI_SPEAK = "speak"
UI_WORKSPACE = "workspace_file"
UI_DESK_MCP = "desk_mcp"
UI_USAGE_PERIOD = "usage_period"


class UiPersistence:
    """Mixin for AgenticWindow: collect, save and restore the UI state."""

    _workspace_file: Path | None = None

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
        }

    def _save_ui(self) -> None:
        save_ui(self._ui_snapshot(), self._chat.settings)

    def _restore_ui(self) -> None:
        ui = load_ui()
        geometry = ui.get(UI_GEOMETRY)
        if isinstance(geometry, str) and geometry:
            self.restoreGeometry(QByteArray.fromBase64(geometry.encode("ascii")))
        section = ui.get(UI_RAIL_SECTION)
        if isinstance(section, str):
            self._rail.select_section(section)
        elif ui.get(UI_CHATS_VISIBLE) is False:
            self._rail.select_section(SECTION_NONE)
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
