"""Window mixin for the milestone panel: scenario workspace and presenter mode."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtGui import QKeySequence, QShortcut

from agent_project.consts import (
    DEMO_DIR_PREFIX,
    MILESTONE_PRESENTER_FONT_SCALE,
    MILESTONE_PRESENTER_OFF,
    MILESTONE_PRESENTER_ON,
    MILESTONE_PRESENTER_SHORTCUT,
)
from agent_project.demo import find_scenario, seed_data_folder
from agent_project.gui.milestones import MilestonesDialog
from agent_project.gui.presenter import PresenterHud, scale_fonts
from agent_project.gui.theme import TOKENS, Tokens, build_qss
from agent_project.paths import data_host, ensure_agentic_tree
from agent_project.scope import RuntimeScope


class DemoSupport:
    """Mixin for AgenticWindow. Uses its _chat, _prompt, _toast and panels."""

    _milestones: MilestonesDialog | None = None
    _demo_dir: TemporaryDirectory | None = None
    _presenter_on = False

    def _init_demo(self) -> None:
        self._hud = PresenterHud(self, lambda: self._topbar.geometry().bottom())
        shortcut = QShortcut(QKeySequence(MILESTONE_PRESENTER_SHORTCUT), self)
        shortcut.activated.connect(self.toggle_presenter)

    def _open_milestones(self) -> None:
        if self._milestones is None:
            self._milestones = MilestonesDialog(lambda: self._chat.settings, self)
            self._milestones.scenario_requested.connect(self.run_scenario)
        self._milestones.show()
        self._milestones.raise_()
        self._milestones.activateWindow()

    def run_scenario(self, scenario_id: str) -> None:
        """Open a throwaway workspace with the fixtures and type the prompt."""
        scenario = find_scenario(scenario_id)
        if scenario is None or self._chat.busy:
            return
        previous = self._demo_dir
        self._demo_dir = TemporaryDirectory(prefix=DEMO_DIR_PREFIX)
        root = Path(self._demo_dir.name)
        ensure_agentic_tree(root)
        seed_data_folder(scenario, data_host(root))
        self._apply_scope(
            RuntimeScope(
                title=scenario.title,
                is_workspace=True,
                workspace_name=scenario.title,
                workspace_dir=root,
                config_root=root,
                management_root=root,
            )
        )
        if previous is not None:
            previous.cleanup()
        self._prompt.setText(scenario.prompt)
        self._prompt.setFocus()

    def toggle_presenter(self) -> None:
        self.set_presenter(not self._presenter_on)

    def set_presenter(self, on: bool) -> None:
        """Bigger type, only the open chat listed, the step HUD and the why card."""
        self._presenter_on = on
        base = Tokens().fonts
        TOKENS.fonts = scale_fonts(base, MILESTONE_PRESENTER_FONT_SCALE) if on else base
        self.setStyleSheet(build_qss(TOKENS))
        self._chat_list.set_presenter(on)
        self._empty.set_presenter(on)
        if not on:
            self._hud.hide()
        self._toast.show_message(
            MILESTONE_PRESENTER_ON if on else MILESTONE_PRESENTER_OFF
        )

    def _update_hud(self) -> None:
        if self._presenter_on:
            self._hud.show()
            self._hud.show_run(self._run_step, self._run_tokens, self._run_cost)
