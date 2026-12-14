"""Default Agentic window: floating glass chat with chats, attachments, workspaces."""

from __future__ import annotations

import json
import logging
import sys
import time
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QInputDialog,
    QLineEdit,
    QMenu,
    QMenuBar,
    QMessageBox,
    QPlainTextEdit,
    QStackedLayout,
    QTextEdit,
    QWidget,
)

from agent_project.agent import AgentResult
from agent_project.attachments import (
    import_host_file,
    is_video_path,
    resolve_typed_image,
)
from agent_project.bluetooth.factory import (
    bluetooth_service,
    is_simulated,
    set_simulated,
)
from agent_project.chat_controller import ChatController, ChatListener
from agent_project.chat_export import export_json, export_markdown
from agent_project.connection import check_connection
from agent_project.consts import (
    APP_NAME,
    DRAFT_ATTACHMENTS_KEY,
    DRAFT_TEXT_KEY,
    GUI_ACTION_ATTACH,
    GUI_ACTION_DELETE_CHAT,
    GUI_ACTION_EDIT_COPY,
    GUI_ACTION_EDIT_CUT,
    GUI_ACTION_EDIT_PASTE,
    GUI_ACTION_EDIT_SELECT_ALL,
    GUI_ACTION_EXPORT_JSON,
    GUI_ACTION_EXPORT_MARKDOWN,
    GUI_ACTION_LEAVE_WORKSPACE,
    GUI_ACTION_MCP,
    GUI_ACTION_MIC,
    GUI_ACTION_NEW_CHAT,
    GUI_ACTION_NEW_WORKSPACE,
    GUI_ACTION_OPEN_WORKSPACE,
    GUI_ACTION_PASTE_IMAGE,
    GUI_ACTION_RENAME_CHAT,
    GUI_ACTION_SEND,
    GUI_ACTION_SETTINGS,
    GUI_ACTION_STOP,
    GUI_ACTION_TOGGLE_CHATS,
    GUI_ACTION_USAGE_CSV,
    GUI_ACTION_USAGE_JSON,
    GUI_ANSWER_ROW,
    GUI_ATTACH_CANT_OPEN,
    GUI_BUSY_HINT,
    GUI_DRAFT_SAVE_MS,
    GUI_EXPORT_DONE,
    GUI_EXPORT_FAILED,
    GUI_EXPORT_FILTER_CSV,
    GUI_EXPORT_FILTER_JSON,
    GUI_EXPORT_FILTER_MARKDOWN,
    GUI_EXPORT_USAGE_DONE,
    GUI_EXPORT_USAGE_TITLE,
    GUI_FILES_GONE,
    GUI_INTERNAL_ERROR,
    GUI_MCP_START,
    GUI_MCP_STOP,
    GUI_MENU_APP,
    GUI_MENU_EDIT,
    GUI_NO_CLIPBOARD_IMAGE,
    GUI_PAINT_FALLBACK_MS,
    GUI_PASTED_IMAGE_NAME,
    GUI_PRINT_EXPIRED,
    GUI_PROVIDER_LABELS,
    GUI_STEPS_TICK_MS,
    GUI_TEST_RUNNING,
    GUI_WINDOW_MIN_HEIGHT,
    GUI_WINDOW_MIN_WIDTH,
    NEW_CHAT_TITLE,
    PRINT_SUBJECT_PREFIX,
    PROVIDERS,
    SECTION_CHATS,
    SECTION_FILES,
    SECTION_NONE,
    STATUS_OK,
    STOP_EMPTY_REPLY,
    TOOL_EXTRACT_FRAMES,
    TOOL_PRINT_DOCUMENT,
    TOOL_SHOW_INTERACTIVE,
    TOOL_SHOW_WIDGET,
    TRANSLUCENCY_OFF,
    VOICE_PREWARM_DELAY_MS,
)
from agent_project.corpus_tool import corpus_host
from agent_project.devices.backends.base import BackendError
from agent_project.devices.factory import device_hub
from agent_project.devices.hub import DeviceHub
from agent_project.errors import is_settings_problem
from agent_project.files.ops import FileOps
from agent_project.files.tree import FileTree
from agent_project.files.unsaved import UnsavedFiles, attach_for_chat
from agent_project.files.viewer import (
    EDITING_MODES,
    FILE_BINARY,
    FILE_IMAGE,
    FILE_MARKDOWN,
    FILE_SVG,
    MODE_EDITING,
    MODE_SPLIT,
    MODE_VISUAL,
    OpenFile,
    ViewerState,
    load_modes,
    load_trust,
    modes_for,
)
from agent_project.gui import open_actions, paint_debug
from agent_project.gui.actions import (
    EXPORT_ACTIONS,
    USAGE_EXPORT_ACTIONS,
    fill_edit_menu,
    fill_menu,
    make_actions,
)
from agent_project.gui.activity import ActivityPanel, step_record
from agent_project.gui.backdrop import BackdropBlur
from agent_project.gui.bluetooth_panel import BluetoothPanel
from agent_project.gui.chat_column import ChatColumn
from agent_project.gui.chat_list import ChatListPanel
from agent_project.gui.chat_view import ChatTranscript
from agent_project.gui.citations import PreviewDialog
from agent_project.gui.composer import local_files
from agent_project.gui.composer_panel import ComposerPanel
from agent_project.gui.demo_support import DemoSupport
from agent_project.gui.devices_panel import DevicesPanel
from agent_project.gui.drag_region import DragRegion
from agent_project.gui.empty_state import EmptyState
from agent_project.gui.error_bubble import ErrorBubble
from agent_project.gui.file_actions_panel import FileActionsPanel
from agent_project.gui.file_card import FileCard
from agent_project.gui.file_drag import dragged_file
from agent_project.gui.file_editing import FileEditing
from agent_project.gui.file_tree_actions import TreeServices
from agent_project.gui.file_tree_panel import FileTreePanel
from agent_project.gui.glass import GlassController
from agent_project.gui.glass import reduce_motion as system_reduce_motion
from agent_project.gui.glass_sleep import install_glass_sleep
from agent_project.gui.grant_card import GrantCard
from agent_project.gui.icon_rail import IconRail
from agent_project.gui.menu_panel import MenuPanel
from agent_project.gui.mode_hint import ModeHint
from agent_project.gui.motion import (
    fade_out,
    install_press_pulse,
    set_reduce_motion,
)
from agent_project.gui.panels import SleepOverlay, paint_backdrop, paint_glass_base
from agent_project.gui.popups import GlassMenu, install_tooltips
from agent_project.gui.ports_panel import PortsPanel
from agent_project.gui.print_card import PrintCard
from agent_project.gui.rail_sections import build_sections
from agent_project.gui.reveal import FirstFrameReveal
from agent_project.gui.section_features import SECTION_FEATURES
from agent_project.gui.settings_dialog import SettingsDialog
from agent_project.gui.shell_layout import ShellLayout
from agent_project.gui.side_dock import SideDock
from agent_project.gui.theme import (
    TOKENS,
    apply_glass_intensity,
    build_qss,
    native_alpha,
)
from agent_project.gui.toast import Toast
from agent_project.gui.topbar import TopBar
from agent_project.gui.transcript_fade import TranscriptFade
from agent_project.gui.ui_persistence import UiPersistence
from agent_project.gui.unsaved_dock import UnsavedDock
from agent_project.gui.usage_page import UsagePage
from agent_project.gui.viewer_consts import (
    ITEM_COPY_REAL,
    ITEM_COPY_VIRTUAL,
    ITEM_REVEAL,
    ITEM_SAVE,
)
from agent_project.gui.viewer_menu import (
    build_file_menu,
    build_mode_menu,
    build_trust_menu,
)
from agent_project.gui.viewer_page import ViewerPage
from agent_project.gui.voice_control import VoiceControl
from agent_project.gui.widget_view import WidgetCard
from agent_project.gui.window_chrome import (
    apply_window_flags,
    hide_window_title,
    safe_top_margin,
)
from agent_project.gui.wizard import WorkspaceWizard
from agent_project.interactive import interactive_request
from agent_project.mcp_catalog import use_catalog
from agent_project.mcp_service import desk_service
from agent_project.mounts import StorePathError
from agent_project.open_targets import OpenTargetError, resolve_for_open
from agent_project.ports.factory import ports_backend
from agent_project.printing.constants import ALLOW_COUNTDOWN_S, OWNER_CANCELLED_JOB
from agent_project.printing.constants import LEVEL_ALLOW as PRINT_LEVEL_ALLOW
from agent_project.printing.printers import list_printers
from agent_project.printing.spool import print_spool
from agent_project.reply_language import empty_reply_text, reply_language
from agent_project.scope import RuntimeScope, global_scope
from agent_project.session import (
    apply_title,
    delete_chat,
    list_chats,
    load_chat,
    rename_chat,
)
from agent_project.settings import (
    AppSettings,
    copy_settings,
    endpoint_of,
    load_settings,
    validate_settings,
)
from agent_project.status_line import format_run_stats, format_status
from agent_project.usage_log import current_workspace
from agent_project.usage_stats import export_csv as export_usage_csv
from agent_project.usage_stats import export_json as export_usage_json
from agent_project.widget_check import widget_request
from agent_project.workspace import load_workspace, window_title

_ATTACH_FILTER = "All files (*.*);;Images (*.png *.jpg *.jpeg *.webp *.gif)"
_IS_MAC = sys.platform == "darwin"
_LOG = logging.getLogger(__name__)


class AgenticWindow(DemoSupport, UiPersistence, FileEditing, QWidget):
    """Glass chat window. One process, one workspace at a time."""

    _answer = Signal(object)
    _cancelled = Signal(object)
    _error = Signal(object)
    _step = Signal(int, float)
    _action = Signal(list, int, float)
    _tool = Signal(str, object, str)
    _confirm_request = Signal(str, str, str)
    _widget = Signal(str, object)
    _legacy = Signal(str, str)
    _file_changed = Signal(str)
    _path_moved = Signal(str, str)
    _path_removed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("window-root")
        self._sleep_overlay = SleepOverlay(self)
        self._chat = ChatController(_GuiListener(self), global_scope(), load_settings())
        self._pending: list[str] = []
        self._unsaved = UnsavedFiles()
        self._attached_from: dict[str, str] = {}
        self._solid = True
        self._active_goal = ""
        self._active_attachments: list[dict[str, str]] = []
        self._active_images: list[str] = []
        self._activity: ActivityPanel | None = None
        self._step_rows: list[dict[str, Any]] = []
        self._step_mark = 0.0
        self._run_started = 0.0
        self._run_step = 0
        self._run_tokens = 0
        self._run_cost = 0.0
        self._error_bubble: ErrorBubble | None = None
        self._narrow = False
        self._last_section = SECTION_CHATS
        self._usage_shown = False
        self._viewer_shown = False
        self._chat_empty = True
        self._handles_connected = False
        self._shown_once = False
        self._sleep = None
        self._painted_since_show = False
        self._reveal = FirstFrameReveal(self, key_of=lambda: self._glass.is_key(self))
        self._safe_top: int | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(GUI_STEPS_TICK_MS)
        self._timer.timeout.connect(self._tick)
        self._draft_timer = QTimer(self)
        self._draft_timer.setSingleShot(True)
        self._draft_timer.setInterval(GUI_DRAFT_SAVE_MS)
        self._draft_timer.timeout.connect(self._save_draft)
        self._step.connect(self._show_step)
        self._action.connect(self._show_action)
        self._tool.connect(self._show_tool)
        self._answer.connect(self._answer_arrived)
        self._cancelled.connect(self._show_cancelled)
        self._error.connect(self._show_error)
        self._confirm_request.connect(self._show_confirm)
        self._widget.connect(self._show_widget)
        self._legacy.connect(self._show_legacy)
        self._turn_widgets: list[dict] = []
        self._turn_saved = False
        self._staged_turn = False
        self._cosmetic_failed = False
        self._print_cards: dict[str, PrintCard] = {}
        self._grant_cards: list[GrantCard] = []
        self._grant_lines: list[str] = []
        self._notice_line = ""
        self._print_records: dict[str, dict] = {}
        use_catalog(self._chat.scope.mcp_catalog())
        self._voice = VoiceControl(self)
        apply_window_flags(self)
        self._glass = GlassController(self._chat.settings.translucency)
        self._build()
        self._glass.prepare(self)
        if self._glass.activate_early(self):
            self._glass.set_alpha(
                self, native_alpha(self._chat.settings.glass_intensity)
            )
        self._voice.heard.connect(self._prompt.insertPlainText)
        self._voice.failed.connect(self._toast.show_message)
        self._apply_scope(self._chat.scope, reset_chat=False)
        self._restore_ui()
        if self._rail.current_section():
            self._show_section(self._rail.current_section())
        self._voice.speak_action.toggled.connect(lambda _on: self._save_ui())
        self._rail.section_changed.connect(lambda _id: self._save_ui())
        self._files_panel.state_changed.connect(self._save_ui)
        self._actions_panel.line_numbers_toggled.connect(lambda _on: self._save_ui())
        self._actions_panel.sync_scroll_toggled.connect(lambda _on: self._save_ui())
        self._viewer_page.split_ratio_changed.connect(lambda _ratio: self._save_ui())
        self._usage.period_changed.connect(lambda _period: self._save_ui())

    @property
    def actions_by_id(self) -> dict[str, Any]:
        """Every window action by id: menus, rail, shortcuts and tests share them."""
        return self._actions

    def _build(self) -> None:
        self.setWindowTitle(APP_NAME)
        self.resize(TOKENS.layout.window_width, TOKENS.layout.window_height)
        self.setMinimumSize(GUI_WINDOW_MIN_WIDTH, GUI_WINDOW_MIN_HEIGHT)
        self.setAcceptDrops(True)
        self._composer = ComposerPanel(self._voice.mic_button, self._voice.status_label)
        self._voice.state_changed.connect(self._composer.mic_level.on_state)
        self._voice.level_changed.connect(self._composer.mic_level.set_level)
        self._actions_panel = FileActionsPanel()
        self._actions_panel.line_numbers_toggled.connect(self._set_line_numbers)
        self._actions_panel.fit_requested.connect(lambda: self._viewer_page.zoom_fit())
        self._actions_panel.actual_size_requested.connect(
            lambda: self._viewer_page.zoom_actual()
        )
        self._prompt = self._composer.prompt
        self._chips = self._composer.chips
        self._send_button = self._composer.send_button
        self._chips.removed.connect(self._remove_attachment)
        self._chips.opened.connect(self._open_attachment)
        self._prompt.file_dragged.connect(self._composer.set_highlight)
        self._prompt.file_dropped.connect(self._drop_file)
        self._prompt.submitted.connect(self._send)
        self._prompt.textChanged.connect(self._draft_timer.start)
        self._prompt.image_pasted.connect(self._paste_image)
        self._prompt.files_pasted.connect(self._attach_paths)
        self._composer.attach_file.connect(self._attach)
        self._composer.paste_image.connect(self._paste_clipboard_image)
        self._composer.send_or_stop.connect(self._send_or_stop)
        self._actions = make_actions(self, self._handlers())
        self._topbar = TopBar(
            [self._actions[key] for key in EXPORT_ACTIONS],
            [self._actions[key] for key in USAGE_EXPORT_ACTIONS],
        )
        self._build_pill()
        app_menu = None if _IS_MAC else self._app_menu()
        self._chat_list = ChatListPanel()
        self._devices_panel = DevicesPanel(self._hub_or_none)
        self._ports_panel = PortsPanel(ports_backend)
        self._bluetooth_panel = BluetoothPanel(
            bluetooth_service, is_simulated, set_simulated
        )
        self._menu_panel = MenuPanel()
        self._files_panel = FileTreePanel(self._file_tree)
        self._viewer = ViewerState(
            self._chat.store,
            self._hub_or_none(),
            load_trust(),
            load_modes(),
            self._save_viewer_modes,
        )
        self._attach_file_actions()
        sections = build_sections(
            self._chat_list,
            self._devices_panel,
            self._ports_panel,
            self._bluetooth_panel,
            self._menu_panel,
            self._files_panel,
        )
        self._dock = SideDock(sections)
        self._rail = IconRail(app_menu, sections)
        self._rail.new_chat.connect(self._new_chat)
        self._rail.settings.connect(self._open_settings)
        self._rail.milestones.connect(self._open_milestones)
        self._dock.settings_requested.connect(self._open_settings)
        self._dock.enable_requested.connect(self._enable_section)
        self._chat_list.opened.connect(self._open_chat)
        self._chat_list.rename_requested.connect(self._rename_chat)
        self._chat_list.delete_requested.connect(self._delete_chat)
        self._rail.section_changed.connect(self._show_section)
        self._log = ChatTranscript()
        self._empty = EmptyState()
        self._empty.suggested.connect(self._suggest)
        self._body = QWidget()
        self._stack = QStackedLayout(self._body)
        self._stack.addWidget(self._empty)
        self._stack.addWidget(self._log)
        self._usage = UsagePage(current_workspace)
        self._stack.addWidget(self._usage)
        self._viewer_page = ViewerPage()
        self._stack.addWidget(self._viewer_page)
        self._viewer_page.back_requested.connect(self._close_viewer)
        self._viewer_page.editing_requested.connect(
            lambda: self._request_mode(MODE_EDITING)
        )
        self._viewer_page.split_ratio_changed.connect(self._set_split_ratio)
        self._actions_panel.sync_scroll_toggled.connect(self._set_sync_scroll)
        self._mode_hint = ModeHint(self, self._topbar.mode_pill)
        self._mode_hint.clicked.connect(lambda: self._request_mode(MODE_EDITING))
        self._topbar.mode_pill.clicked.connect(self._mode_hint.dismiss)
        self._viewer_page.typing_attempted.connect(self._mode_hint.attempt)
        self.installEventFilter(self._viewer_page.keys)
        self._init_file_editing()
        self._files_panel.file_activated.connect(self._open_file)
        self._menu_panel.usage_requested.connect(self._show_usage)
        self._log.empty_changed.connect(self._show_empty)
        self._lay_out()
        self._column.insets_changed.connect(
            lambda top, _bottom: self._set_page_inset(top)
        )
        self._drag = DragRegion(self)
        for widget in (self, self._topbar, self._rail, self._empty):
            self._drag.watch(widget)
        self._toast = Toast(self)
        self._devices_panel.message.connect(self._toast.show_message)
        self._ports_panel.message.connect(self._toast.show_message)
        self._bluetooth_panel.message.connect(self._toast.show_message)
        self._log.citation_opened.connect(self._open_citation)
        self._log.file_open_requested.connect(self._open_written_file)
        self._log.tooltip_for = self._citation_tooltip
        self._log.retry_requested.connect(self._retry)
        self._log.settings_requested.connect(self._open_settings)
        self._log.widget_fix_requested.connect(self._ask_widget_fix)
        self._log.focus_released.connect(self._prompt.setFocus)
        QApplication.instance().installEventFilter(self)
        install_press_pulse(QApplication.instance())
        self._menubar = self._global_menu_bar() if _IS_MAC else None
        self._apply_appearance()
        self._init_demo()
        self._update_status()

    def _file_tree(self) -> FileTree:
        return FileTree(self._chat.store, self._hub_or_none())

    def _attach_file_actions(self) -> None:
        """The tree writes with the window's store, hub and viewer trust."""
        self._files_panel.attach(
            TreeServices(
                ops_source=lambda: FileOps(
                    self._chat.store, self._hub_or_none(), self._viewer.trust
                ),
                trust_source=lambda: self._viewer.trust,
                on_trusted=lambda: self._viewer.trust.save(self._chat.settings),
                hub_source=self._hub_or_none,
                notice=lambda text: self._toast.show_message(text),
                notice_action=lambda *args: self._toast.show_action(*args),
                unsaved_source=lambda: self._unsaved.unsaved(),
            )
        )

    def _hub_or_none(self) -> DeviceHub | None:
        try:
            return device_hub()
        except BackendError:
            return None

    def _lay_out(self) -> None:
        self._column = ChatColumn(
            self._body, self._topbar, self._composer, self._actions_panel
        )
        self._column.resized.connect(self._composer.fit_to)
        self._column.insets_changed.connect(self._log.set_insets)
        self._column.glass_changed.connect(self._log.set_column_edges)
        self._column.insets_changed.connect(self._empty.set_insets)
        self._backdrop = BackdropBlur(self._stack.currentWidget())
        self._stack.currentChanged.connect(self._follow_view)
        self._viewer_page.scrolled.connect(self._backdrop.scrolled)
        self._viewer_page.content_changed.connect(self._backdrop.touch)
        self._backdrop.solid_of = lambda: self._solid_look
        self._backdrop.ready_of = lambda: self._painted_since_show
        self._composer.set_backdrop(self._backdrop)
        self._actions_panel.set_backdrop(self._backdrop)
        self._topbar.set_backdrop(self._backdrop)
        self._column.setParent(self)
        self._rail.setParent(self)
        self._unsaved_dock = UnsavedDock()
        self._unsaved_dock.file_requested.connect(self._open_file)
        self._unsaved_dock.reordered.connect(self._reorder_unsaved)
        self._shell = ShellLayout(
            self, self._rail, self._dock, self._column, self._unsaved_dock
        )
        self._shell.hold_blur = self._backdrop.hold
        self._column.adopt_controls(self)
        self._fade = TranscriptFade(
            self._log, top_control=self._topbar, bottom_control=self._composer
        )

    def _build_pill(self) -> None:
        pill = self._topbar.model_pill
        pill.provider_chosen.connect(self._switch_provider)
        pill.test_requested.connect(self._test_connection)
        pill.settings_requested.connect(self._open_settings)
        pill.file_menu_requested.connect(self._popup_file_menu)
        self._topbar.lock_button.clicked.connect(lambda: self._popup_trust_menu())
        self._topbar.mode_pill.clicked.connect(self._popup_mode_menu)

    def _handlers(self) -> dict[str, Any]:
        return {
            GUI_ACTION_NEW_CHAT: self._new_chat,
            GUI_ACTION_RENAME_CHAT: self._rename_current,
            GUI_ACTION_DELETE_CHAT: self._delete_current,
            GUI_ACTION_TOGGLE_CHATS: self._toggle_chats,
            GUI_ACTION_ATTACH: self._attach,
            GUI_ACTION_PASTE_IMAGE: self._paste_clipboard_image,
            GUI_ACTION_MIC: self._voice.toggle,
            GUI_ACTION_SEND: self._send,
            GUI_ACTION_STOP: self._stop,
            GUI_ACTION_SETTINGS: self._open_settings,
            GUI_ACTION_MCP: self._toggle_desk_mcp,
            GUI_ACTION_NEW_WORKSPACE: self._new_workspace,
            GUI_ACTION_OPEN_WORKSPACE: self._open_workspace,
            GUI_ACTION_LEAVE_WORKSPACE: self._leave_workspace,
            GUI_ACTION_EXPORT_MARKDOWN: lambda: self._export(export_markdown, "md"),
            GUI_ACTION_EXPORT_JSON: lambda: self._export(export_json, "json"),
            GUI_ACTION_USAGE_CSV: lambda: self._export_usage(export_usage_csv, "csv"),
            GUI_ACTION_USAGE_JSON: lambda: self._export_usage(
                export_usage_json, "json"
            ),
            GUI_ACTION_EDIT_CUT: lambda: self._prompt.cut(),
            GUI_ACTION_EDIT_COPY: lambda: self._prompt.copy(),
            GUI_ACTION_EDIT_PASTE: lambda: self._prompt.paste(),
            GUI_ACTION_EDIT_SELECT_ALL: lambda: self._prompt.selectAll(),
        }

    def _app_menu(self) -> QMenu:
        menu = GlassMenu(self)
        fill_menu(menu, self._actions, [self._voice.speak_action])
        menu.aboutToShow.connect(self._refresh_mcp)
        return menu

    def _global_menu_bar(self) -> QMenuBar:
        """The macOS menu bar at the top of the screen. Nothing shows in the window."""
        bar = QMenuBar()
        app = bar.addMenu(GUI_MENU_APP)
        fill_menu(app, self._actions, [self._voice.speak_action])
        app.aboutToShow.connect(self._refresh_mcp)
        fill_edit_menu(bar.addMenu(GUI_MENU_EDIT), self._actions)
        return bar

    # ---- glass and chrome -------------------------------------------------

    def _panels(self) -> list:
        return [
            self._rail,
            self._dock,
            self._unsaved_dock,
            self._composer,
            self._actions_panel,
        ]

    def _apply_appearance(self) -> None:
        """Everything the Appearance tab controls, from the saved settings."""
        settings = self._chat.settings
        set_reduce_motion(settings.reduce_motion or system_reduce_motion())
        self._apply_glass_intensity(settings.glass_intensity)
        self._rail.set_features(settings)
        self._dock.refresh(settings)

    def _apply_glass_intensity(self, intensity: int) -> None:
        """Live: recolour the glass tokens, the style sheet and native glass."""
        apply_glass_intensity(intensity)
        app = QApplication.instance()
        qss = build_qss(TOKENS)
        if app is not None and qss != app.styleSheet():
            paint_debug.log("app.setStyleSheet (changed)", caller=True)
            app.setStyleSheet(qss)
        self._apply_translucency(intensity)
        self._glass.set_alpha(self, native_alpha(intensity))

    def _apply_translucency(self, intensity: int | None = None) -> None:
        if intensity is None:
            intensity = self._chat.settings.glass_intensity
        self._solid_look = intensity <= TOKENS.glass.minimum
        self._solid = (
            self._chat.settings.translucency == TRANSLUCENCY_OFF or self._solid_look
        )
        for panel in self._panels():
            panel.set_solid(self._solid)
        self._topbar.set_solid(self._solid)
        self._fade.set_active(not self._solid)
        self.update()

    def prewarm_voice(self) -> None:
        """Load the speech stack in the background so the first click is instant."""
        self._voice.prewarm()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        paint_debug.log("showEvent")
        paint_debug.log_native(self)
        paint_debug.log_native_timeline(self)
        self._glass.make_key(self)
        if not self._shown_once:
            self._shown_once = True
            self._painted_since_show = False
            QTimer.singleShot(GUI_PAINT_FALLBACK_MS, self, self._assume_painted)
            self._reveal.on_show()
            hide_window_title(self)
        self._update_safe_area()
        handle = self.windowHandle()
        if handle is not None and not self._handles_connected:
            self._handles_connected = True
            handle.screenChanged.connect(lambda _screen: self._update_safe_area())
            QApplication.instance().applicationStateChanged.connect(
                lambda _state: paint_debug.log_native_timeline(self, "app state")
            )
            if paint_debug.enabled():
                handle.installEventFilter(paint_debug.ExposeLogger(self))
                handle.windowStateChanged.connect(
                    lambda state: paint_debug.log(f"QWindow windowStateChanged {state}")
                )
                handle.visibilityChanged.connect(
                    lambda vis: paint_debug.log(f"QWindow visibilityChanged {vis}")
                )
            paint_debug.install_native_ledger(self)
        if self._glass.activate(self, TOKENS.radii.window):
            paint_debug.log("glass: activate done")
            self._glass.set_alpha(
                self, native_alpha(self._chat.settings.glass_intensity)
            )
        if self._sleep is None:
            self._sleep = install_glass_sleep(self, self._glass)

    def set_sleep_level(self, level: float) -> None:
        """How much of the asleep grey covers the window (0 none, 1 solid)."""
        self._sleep_overlay.set_level(level)

    def _assume_painted(self) -> None:
        """Blur may start even when no paint event arrived after a show."""
        if self._painted_since_show or not self.isVisible():
            return
        paint_debug.log("no paint after show: assuming painted")
        self._painted_since_show = True
        self._backdrop.invalidate()

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().changeEvent(event)
        if event.type() in (QEvent.Type.ActivationChange, QEvent.Type.WindowActivate):
            paint_debug.log(
                f"changeEvent {event.type().name} active={self.isActiveWindow()}"
            )
            return
        if event.type() != QEvent.Type.WindowStateChange:
            return
        paint_debug.log(f"changeEvent WindowStateChange {self.windowState()}")
        paint_debug.log_native_timeline(self, "state change")
        was_minimised = bool(event.oldState() & Qt.WindowState.WindowMinimized)
        if paint_debug.no_restore_hooks():
            return
        if was_minimised and not self.isMinimized():
            self._glass.make_key(self)

    def paintEvent(self, _event) -> None:  # noqa: N802
        if paint_debug.enabled():
            veil = self._glass.window_active and not self._solid_look
            paint_debug.log(f"paint: veil={veil} rect={self.width()}x{self.height()}")
        if not self._painted_since_show:
            self._painted_since_show = True
            paint_debug.log("first paint after show")
            self._backdrop.invalidate()
            self._reveal.on_painted()
        if self._glass.window_active and not self._solid_look:
            paint_glass_base(self)
            return
        paint_backdrop(self, self._solid)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sleep_overlay.setGeometry(self.rect())
        self._shell.relayout()
        self._update_safe_area()
        self._hud.place()
        narrow = self.width() <= TOKENS.layout.narrow_window
        if narrow == self._narrow:
            return
        self._narrow = narrow
        self._rail.select_section(
            SECTION_NONE if narrow else self._last_section or SECTION_CHATS
        )

    def _update_safe_area(self) -> None:
        """The top bar is the title-bar row; rail buttons start below the lights."""
        safe = safe_top_margin(self)
        if safe == self._safe_top:
            return
        self._safe_top = safe
        self._topbar.set_height(max(safe, TOKENS.layout.titlebar_min))
        self._column.relayout()
        self._shell.set_top_inset(max(safe, TOKENS.spacing.md))

    def _toggle_chats(self) -> None:
        current = self._rail.current_section()
        self._rail.select_section(
            SECTION_NONE if current else self._last_section or SECTION_CHATS
        )

    def _follow_view(self, _index: int) -> None:
        """The glass blurs the view that is on show: chat, file or Usage."""
        self._backdrop.set_source(self._stack.currentWidget())

    def _show_section(self, section_id: str) -> None:
        """Open a section's page, or slide the whole side panel away."""
        if section_id == SECTION_CHATS:
            self._leave_usage()
        if section_id:
            self._last_section = section_id
            self._dock.show_section(section_id, self._chat.settings)
        self._shell.set_open(bool(section_id))
        self._backdrop.touch()

    def _show_empty(self, empty: bool) -> None:
        self._chat_empty = empty
        if self._usage_shown or self._viewer_shown:
            return
        self._stack.setCurrentWidget(self._empty if empty else self._log)

    def _show_usage(self) -> None:
        """Put the Usage page where the chat is; the composer steps aside."""
        self._close_viewer(show_chat=False)
        self._usage.reload()
        self._usage_shown = True
        self._stack.setCurrentWidget(self._usage)
        self._composer.hide()
        self._topbar.set_page(usage=True)

    def _leave_usage(self) -> None:
        """Bring the chat (or its empty state) and the composer back."""
        if not self._usage_shown:
            return
        self._usage_shown = False
        self._composer.show()
        self._topbar.set_page(usage=False)
        self._show_empty(self._chat_empty)

    def _set_page_inset(self, top: int) -> None:
        self._usage.set_top_inset(top)
        self._viewer_page.set_top_inset(top)

    # ---- file viewer ------------------------------------------------------

    def _open_file(self, virtual: str) -> None:
        """Show a file where the chat is. A path the viewer refuses stays shut."""
        if self._local_file_missing(virtual):
            self._file_vanished(virtual)
            return
        try:
            opened = self._viewer.open(virtual)
        except StorePathError:
            return
        self._leave_usage()
        self._viewer_shown = True
        opened, text = self._restore_buffer(opened)
        self._viewer_page.show_file(opened, text, self._viewer.data)
        self._stack.setCurrentWidget(self._viewer_page)
        self._composer.hide()
        self._show_actions()
        self._topbar.show_file(
            opened.name,
            bool(modes_for(opened.kind)),
            self._viewer.trust.is_trusted(virtual),
        )
        self._topbar.set_mode(opened.mode)
        self._refresh_tools(opened)
        self._begin_file_session(virtual)
        self._bind_buffer(opened)

    def _file_vanished(self, virtual: str) -> None:
        """A row led to a file that is gone: drop the row and say so, in English."""
        self._files_panel.forget(virtual)
        self._toast.show_message(GUI_FILES_GONE)
        opened = self._viewer.open_file
        if self._viewer_shown and opened is not None and opened.virtual == virtual:
            self._close_viewer()

    def _close_viewer(self, show_chat: bool = True) -> None:
        """Drop the file; the chat and the composer come back unless Usage follows."""
        if not self._viewer_shown:
            return
        self._viewer.close()
        self._viewer_shown = False
        self._mode_hint.dismiss()
        self._end_file_session()
        self._refresh_unsaved_dock()
        self._viewer_page.clear()
        self._topbar.hide_file()
        self._actions_panel.hide()
        if not show_chat:
            return
        self._composer.show()
        self._show_empty(self._chat_empty)

    def _show_actions(self) -> None:
        """The quick actions take the composer's place; the draft stays in it."""
        self._viewer_page.set_bottom_inset(self._actions_panel.sizeHint().height())
        self._actions_panel.show()
        self._actions_panel.raise_()

    def _refresh_tools(self, opened: OpenFile) -> None:
        """Show the quick actions that fit this file and mode."""
        zoom = opened.kind == FILE_IMAGE or (
            opened.kind == FILE_SVG and opened.mode == MODE_VISUAL
        )
        sync = opened.kind == FILE_MARKDOWN and opened.mode == MODE_SPLIT
        self._actions_panel.show_tools(zoom, not zoom, sync)

    def _set_split_ratio(self, ratio: float) -> None:
        self._split_ratio = ratio

    def _set_sync_scroll(self, on: bool) -> None:
        self._sync_scroll_on = on
        self._viewer_page.set_sync_scroll(on)

    def _set_line_numbers(self, on: bool) -> None:
        self._line_numbers_on = on
        self._viewer_page.set_line_numbers(on)

    def _popup_file_menu(self) -> None:
        opened = self._viewer.open_file
        if opened is None:
            return
        clipboard = QApplication.clipboard()
        menu = build_file_menu(
            self,
            opened,
            self._viewer.trust.is_trusted(opened.virtual),
            {
                ITEM_COPY_VIRTUAL: lambda: clipboard.setText(opened.virtual),
                ITEM_COPY_REAL: lambda: clipboard.setText(opened.real),
                ITEM_SAVE: self._save_open_file,
                ITEM_REVEAL: lambda: self._reveal_open_file(opened.virtual),
            },
        )
        pill = self._topbar.model_pill
        menu.exec(pill.mapToGlobal(pill.rect().bottomLeft()))

    def _reveal_open_file(self, virtual: str) -> None:
        self._rail.select_section(SECTION_FILES)
        self._files_panel.reveal(virtual)

    def _popup_trust_menu(self, then_mode: str = "", then_save: bool = False) -> None:
        """Offer to trust the open file or its folder; Cancel changes nothing."""
        opened = self._viewer.open_file
        if opened is None:
            return
        trust = self._viewer.trust

        def trusted(remember) -> None:
            remember()
            trust.save(self._chat.settings)
            self._lock_trusted()
            if then_mode:
                self._set_mode(then_mode)
            if then_save:
                self._save_open_file()

        menu = build_trust_menu(
            self,
            opened.virtual,
            lambda: trusted(lambda: trust.trust_file(opened.virtual)),
            lambda folder: trusted(lambda: trust.trust_path(folder)),
        )
        anchor = self._topbar.mode_pill if then_mode else self._topbar.lock_button
        menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))

    def _lock_trusted(self) -> None:
        fade_out(self._topbar.lock_button)

    def _popup_mode_menu(self) -> None:
        """The other modes this file can be in. The current one is not listed."""
        opened = self._viewer.open_file
        if opened is None:
            return
        others = tuple(m for m in modes_for(opened.kind) if m != opened.mode)
        if not others:
            return
        menu = build_mode_menu(self, others, self._request_mode)
        pill = self._topbar.mode_pill
        menu.exec(pill.mapToGlobal(pill.rect().bottomLeft()))

    def _request_mode(self, mode: str) -> None:
        """Switch now, or after the owner trusts the file when the mode edits."""
        opened = self._viewer.open_file
        if opened is None:
            return
        if mode not in EDITING_MODES or self._viewer.trust.is_trusted(opened.virtual):
            self._set_mode(mode)
            return
        self._popup_trust_menu(then_mode=mode)

    def _set_mode(self, mode: str) -> None:
        self._viewer.set_mode(mode)
        self._mode_hint.dismiss()
        opened = self._viewer.open_file
        if opened is not None:
            self._topbar.set_mode(opened.mode)
            self._viewer_page.show_mode(opened)
            self._refresh_tools(opened)
            self._sync_buffer()

    def _suggest(self, text: str) -> None:
        self._prompt.setText(text)
        self._prompt.setFocus()

    # ---- attachments ------------------------------------------------------

    def _attach(self) -> None:
        path, _picked = QFileDialog.getOpenFileName(
            self, "Attach file", "", _ATTACH_FILTER
        )
        if path:
            self._attach_path(Path(path))

    def _attach_path(self, path: Path) -> None:
        try:
            virtual = import_host_file(self._chat.scope, path)
        except StorePathError as error:
            QMessageBox.warning(self, APP_NAME, str(error))
            return
        if virtual not in self._pending:
            self._pending.append(virtual)
        self._refresh_chips()

    def _attach_paths(self, paths: list[Path]) -> None:
        for path in paths:
            self._attach_path(path)

    def _paste_image(self, image: QImage) -> None:
        with TemporaryDirectory() as folder:
            target = Path(folder) / GUI_PASTED_IMAGE_NAME
            if image.save(str(target)):
                self._attach_path(target)

    def _paste_clipboard_image(self) -> None:
        files = local_files(QApplication.clipboard().mimeData())
        if files:
            self._attach_paths(files)
            return
        image = QApplication.clipboard().image()
        if image.isNull():
            self._toast.show_message(GUI_NO_CLIPBOARD_IMAGE)
            return
        self._paste_image(image)

    def dragEnterEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if dragged_file(event.mimeData()):
            self._track_file_drag(event)
            return
        if event.mimeData().hasUrls():
            self._composer.set_highlight(True)
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        if dragged_file(event.mimeData()):
            self._track_file_drag(event)
            return
        super().dragMoveEvent(event)

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self._composer.set_highlight(False)
        super().dragLeaveEvent(event)

    def _chat_visible(self) -> bool:
        return not (self._viewer_shown or self._usage_shown)

    def _track_file_drag(self, event) -> None:
        """A dragged file is welcome over the chat column, and only while it shows."""
        over_chat = self._chat_visible() and self._column.geometry().contains(
            event.position().toPoint()
        )
        self._composer.set_highlight(over_chat)
        if over_chat:
            event.acceptProposedAction()
            return
        event.ignore()

    def _drop_file(self, virtual: str) -> None:
        """Attach a dragged file. Anything that cannot be attached is ignored."""
        earlier = self._attached_from.get(virtual)
        if earlier in self._pending:
            return
        try:
            attached = attach_for_chat(
                self._chat.scope,
                self._chat.store,
                self._hub_or_none(),
                self._unsaved,
                virtual,
            )
        except (StorePathError, OSError, BackendError):
            return
        self._attached_from[virtual] = attached
        if attached not in self._pending:
            self._pending.append(attached)
        self._refresh_chips()

    def dropEvent(self, event) -> None:  # noqa: N802
        self._composer.set_highlight(False)
        virtual = dragged_file(event.mimeData())
        if virtual:
            self._track_file_drag(event)
            self._composer.set_highlight(False)
            if event.isAccepted():
                self._drop_file(virtual)
            return
        for url in event.mimeData().urls():
            if url.isLocalFile():
                self._attach_path(Path(url.toLocalFile()))
        event.acceptProposedAction()

    # ---- running a turn ---------------------------------------------------

    def _send_or_stop(self) -> None:
        if self._chat.busy:
            self._stop()
            return
        self._send()

    def _stop(self) -> None:
        if self._chat.busy:
            self._block_open_grants()
            self._chat.cancel()
            return
        if self._bluetooth_panel.close_drawer():
            return
        if self._rail.current_section():
            self._rail.select_section(SECTION_NONE)

    def _send(self) -> None:
        typed = self._prompt.text()
        pending = list(self._pending)
        if self._chat.busy and typed:
            self._toast.show_message(GUI_BUSY_HINT)
        if self._chat.busy or (not typed and not pending):
            return
        attached = list(pending)
        for token in typed.split():
            if not token.startswith("/"):
                continue
            try:
                virtual = resolve_typed_image(self._chat.store, token)
            except StorePathError:
                continue
            if virtual not in attached:
                attached.append(virtual)
        previews = [(path, self._host_for(path)) for path in pending]
        self._pending = []
        self._refresh_chips()
        self._prompt.clear()
        self._draft_timer.stop()
        self._chat.set_draft("", [])
        self._log.add_user(typed, previews)
        self._active_goal = typed
        self._active_attachments = _attachment_records(pending, self._host_for)
        self._active_images = attached
        self._stage_turn()
        self._start_run()

    def _retry(self) -> None:
        if self._chat.busy or not (self._active_goal or self._active_attachments):
            return
        if self._error_bubble is not None:
            self._error_bubble.deleteLater()
            self._error_bubble = None
        self._start_run()

    def _start_run(self) -> None:
        self._turn_widgets = []
        self._turn_saved = False
        self._print_records = {}
        self._grant_lines = []
        self._notice_line = ""
        self._activity = self._log.add_activity()
        self._step_rows = []
        self._run_started = time.monotonic()
        self._step_mark = self._run_started
        self._run_step = 0
        self._run_tokens = 0
        self._run_cost = 0.0
        self._set_busy(True)
        self._chat.save(title_hint=self._active_goal)
        self._cosmetic(self._reload_chats)
        self._chat.start(self._active_goal, self._active_images)

    def _set_busy(self, busy: bool) -> None:
        self._composer.set_busy(busy)
        self._actions[GUI_ACTION_SEND].setEnabled(not busy)
        self._actions[GUI_ACTION_STOP].setEnabled(busy)
        if busy:
            self._timer.start()
            return
        self._timer.stop()
        if self._composer_may_take_focus():
            self._prompt.setFocus()
        self._update_status()

    @staticmethod
    def _composer_may_take_focus() -> bool:
        """After a run the composer gets focus back unless a game holds it."""
        return not isinstance(QApplication.focusWidget(), WidgetCard)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt naming
        """Game keys steer the last-clicked game while the composer is empty."""
        if (
            event.type() != QEvent.Type.KeyPress
            or QApplication.activeWindow() is not self
        ):
            return super().eventFilter(watched, event)
        focused = QApplication.focusWidget()
        typing = isinstance(focused, QLineEdit | QPlainTextEdit | QTextEdit)
        if typing and (focused is not self._prompt or self._prompt.toPlainText()):
            return super().eventFilter(watched, event)
        if WidgetCard.route_key(event):
            return True
        return super().eventFilter(watched, event)

    def _elapsed(self) -> float:
        return time.monotonic() - self._run_started

    def _remember_step(self, name: str, arguments: Any, observation: str) -> None:
        duration = time.monotonic() - self._step_mark
        self._step_mark = time.monotonic()
        self._step_rows.append(step_record(name, arguments, observation, duration))

    def _tick(self) -> None:
        if self._activity is not None:
            self._activity.refresh(self._elapsed())
        self._update_status()

    def _update_status(self) -> None:
        """Refresh the model pill; its tooltip shows live stats during a run."""
        provider, model = self._chat.model_label
        self._topbar.model_pill.set_model(provider, self._models_by_provider())
        if not self._chat.busy:
            return
        self._topbar.model_pill.set_stats(
            format_status(
                provider,
                model,
                self._run_step,
                self._run_tokens,
                self._run_cost,
                self._elapsed(),
            )
        )

    def _models_by_provider(self) -> dict[str, str]:
        settings = self._chat.settings
        return {
            provider: endpoint_of(replace(settings, provider=provider))[2]
            for provider in PROVIDERS
        }

    def _show_step(self, step: int, cost_usd: float) -> None:
        self._run_step = step
        self._run_cost = cost_usd
        if self._activity is not None:
            self._activity.refresh(self._elapsed(), step)
        self._update_status()
        self._update_hud()

    def _show_action(self, names: list, tokens: int, cost_usd: float) -> None:
        self._run_tokens = tokens
        self._run_cost = cost_usd
        if self._activity is not None:
            self._activity.add_calls([str(name) for name in names])
        self._update_status()
        self._update_hud()

    def _show_tool(self, name: str, arguments: Any, observation: str) -> None:
        if name == TOOL_PRINT_DOCUMENT:
            self._show_print_result(arguments, observation)
        self._show_file_card(observation)
        if self._activity is not None:
            self._activity.finish_call(
                name, arguments, observation, self._frame_thumb(name, observation)
            )
        self._remember_step(name, arguments, observation)

    def _frame_thumb(self, name: str, observation: str) -> QPixmap | None:
        """The frame grid, shown under the extract_frames step. Other tools skip."""
        if name != TOOL_EXTRACT_FRAMES:
            return None
        try:
            payload = json.loads(observation)
        except json.JSONDecodeError:
            return None
        if not isinstance(payload, dict):
            return None
        path = payload.get("path")
        if not isinstance(path, str) or path == "":
            return None
        try:
            _virtual, host = self._chat.store.resolve(path)
        except StorePathError:
            return None
        pixmap = QPixmap(str(host))
        if pixmap.isNull():
            return None
        return pixmap

    def _show_print_result(self, arguments: Any, observation: str) -> None:
        """Tell the card what `lp` answered."""
        try:
            reply = json.loads(observation)
            call = json.loads(arguments) if isinstance(arguments, str) else arguments
        except json.JSONDecodeError:
            return
        card = self._print_cards.get(str(call.get("print_id")))
        if card is not None:
            card.show_result(reply)
            self._sync_print_record(card)

    def _show_file_card(self, observation: str) -> None:
        """A card for a document, spreadsheet or PDF the agent just wrote."""
        try:
            reply = json.loads(observation)
        except json.JSONDecodeError:
            return
        if not isinstance(reply, dict) or reply.get("status") != STATUS_OK:
            return
        kind, path = reply.get("file_kind"), reply.get("path")
        if not isinstance(kind, str) or not isinstance(path, str):
            return
        detail = str(reply.get("message", ""))
        card = FileCard(path, kind, detail)
        card.open_requested.connect(self._open_written_file)
        self._turn_widgets.append(
            {"kind": "file", "path": path, "file_kind": kind, "detail": detail}
        )
        self._log.add_card(card)

    def _open_written_file(self, virtual: str) -> None:
        try:
            target = resolve_for_open(self._chat.store, virtual)
        except OpenTargetError as error:
            self._toast.show_message(str(error))
            return
        open_actions.open_host(target.host)

    def _finish_run(self, steps: int, answered: bool = False) -> None:
        if answered:
            self._remember_step(GUI_ANSWER_ROW, {}, "")
        if self._activity is not None:
            self._activity.finish(steps, self._elapsed(), answered)
            self._activity = None
        self._set_busy(False)
        self._expire_open_print_cards()

    def _expire_open_print_cards(self) -> None:
        """Stop Allow on cards nobody is waiting on. A result stays as it is."""
        for card in self._print_cards.values():
            card.expire(GUI_PRINT_EXPIRED)
            self._sync_print_record(card)

    def _answer_arrived(self, result: AgentResult) -> None:
        """An empty model reply is a failure the owner can retry, not an answer."""
        if result.stop_reason == STOP_EMPTY_REPLY and not self._turn_widgets:
            self._show_error(
                RuntimeError(empty_reply_text(reply_language(self._active_goal)))
            )
            return
        self._show_answer(result)

    def _cosmetic(self, step, *args) -> None:
        """Run a decorative step; its failure never loses the turn."""
        try:
            step(*args)
        except Exception:
            _LOG.exception("Reply step %s failed", getattr(step, "__name__", step))
            self._cosmetic_failed = True

    def _tell_if_cosmetic_failed(self) -> None:
        if not self._cosmetic_failed:
            return
        self._cosmetic_failed = False
        self._toast.show_message(GUI_INTERNAL_ERROR)

    def _show_answer(self, result: AgentResult) -> None:
        self._cosmetic_failed = False
        self._finish_run(result.steps, answered=bool(result.answer.strip()))
        self._notice_line = result.system_line
        if result.system_line:
            self._log.add_system_line(result.system_line)
        self._cosmetic(
            self._log.add_agent,
            result.answer,
            result.cited_paths,
            result.image_fields,
        )
        self._save_turn(
            result.answer, list(result.cited_paths), list(result.image_fields)
        )
        self._cosmetic(self._show_run_stats, result)
        self._cosmetic(self._voice.speak_answer, result.answer)
        self._cosmetic(self._reload_chats)
        self._tell_if_cosmetic_failed()

    def _show_run_stats(self, result: AgentResult) -> None:
        self._topbar.model_pill.set_stats(
            format_run_stats(
                self._chat.model_label[0],
                result.steps,
                result.total_tokens,
                result.elapsed_s,
                result.cost_usd,
            )
        )

    def _show_cancelled(self, result: AgentResult) -> None:
        """A stopped run still keeps the cards it already showed."""
        self._finish_run(result.steps, answered=bool(result.answer.strip()))
        self._save_turn(
            result.answer, list(result.cited_paths), list(result.image_fields)
        )
        self._show_answer(result)

    def _show_error(self, error: Exception) -> None:
        self._cosmetic_failed = False
        self._finish_run(self._run_step)
        self._error_bubble = self._log.add_error(str(error), is_settings_problem(error))
        self._save_turn("", [], [])
        self._cosmetic(self._reload_chats)
        self._tell_if_cosmetic_failed()

    def _save_turn(
        self, answer: str, cited: list[str], image_fields: list[str]
    ) -> None:
        """Store this run once. A later end of the same run does not write again."""
        if self._turn_saved:
            return
        self._turn_saved = True
        for card in self._print_cards.values():
            self._sync_print_record(card)
        turns = list(self._chat.session.get("turns") or [])
        turn = {
            "goal": self._active_goal,
            "answer": answer,
            "cited": cited,
            "image_fields": image_fields,
            "attachments": self._active_attachments,
            "interactive": list(self._turn_widgets),
        }
        if self._step_rows:
            turn["steps"] = list(self._step_rows)
            turn["step_count"] = self._run_step
            turn["elapsed_s"] = self._elapsed()
        if self._grant_lines:
            turn["grants"] = list(self._grant_lines)
        if self._notice_line:
            turn["notices"] = [self._notice_line]
        if self._staged_turn and turns:
            turns[-1] = turn
            self._staged_turn = False
        else:
            turns.append(turn)
        self._chat.session["turns"] = turns
        self._chat.save()

    def _stage_turn(self) -> None:
        """Remember the attachments before the run, so a reload can draw them."""
        turns = list(self._chat.session.get("turns") or [])
        turns.append(
            {
                "goal": self._active_goal,
                "answer": "",
                "cited": [],
                "image_fields": [],
                "attachments": self._active_attachments,
                "interactive": [],
            }
        )
        self._chat.session["turns"] = turns
        self._staged_turn = True

    # ---- citations, widgets, confirm --------------------------------------

    def _open_citation(self, virtual: str) -> None:
        try:
            target = resolve_for_open(self._chat.store, virtual)
        except OpenTargetError as error:
            self._toast.show_message(str(error))
            return
        if target.kind == "dir":
            open_actions.open_host(target.host)
            return
        PreviewDialog(target.virtual, target.host, self).exec()

    def _citation_tooltip(self, virtual: str) -> str:
        try:
            return str(resolve_for_open(self._chat.store, virtual).host)
        except OpenTargetError as error:
            return str(error)

    def _show_widget(self, title: str, spec: dict) -> None:
        self._turn_widgets.append({"title": title, "spec": spec})
        self._log.add_widget(title, spec)

    def _show_legacy(self, title: str, code: str) -> None:
        self._turn_widgets.append({"title": title, "code": code})
        self._log.add_legacy_widget(title, code)

    def _ask_widget_fix(self, request: str) -> None:
        if self._chat.busy:
            return
        self._prompt.setText(request)
        self._send()

    def _show_print_card(self, subject: str) -> None:
        """A print request is a card in the chat, not a modal dialog."""
        spool = print_spool()
        job = spool.get(subject.removeprefix(PRINT_SUBJECT_PREFIX))
        if job is None:
            self._chat.answer_confirm(False)
            return
        card = PrintCard(job, list_printers())
        card.decided.connect(self._chat.answer_confirm)
        card.decided.connect(lambda _yes, card=card: self._sync_print_record(card))
        card.job_cancel_finished.connect(
            lambda text, card=card: self._remember_print_cancel(card, text)
        )
        self._track_print(card)
        self._print_cards[job.print_id] = card
        self._log.add_card(card)
        if self._chat.settings.print_permission == PRINT_LEVEL_ALLOW:
            card.start_countdown(ALLOW_COUNTDOWN_S)

    def _track_print(self, card: PrintCard) -> None:
        job = card.job
        record = {
            "kind": "print",
            "print_id": job.print_id,
            "title": job.title,
            "pages": job.pages,
            "paper": job.paper,
            "printer": job.printer,
            "printer_name": job.printer_name,
            "copies": job.copies,
            "job_id": job.job_id,
            "result": job.result,
            "status": card.status.text(),
            "status_tone": str(card.status.property("tone") or ""),
        }
        self._turn_widgets.append(record)
        self._print_records[job.print_id] = record

    def _sync_print_record(self, card: PrintCard) -> None:
        record = self._print_records.get(card.job.print_id)
        if record is None:
            return
        job = card.job
        record["paper"] = job.paper
        record["printer"] = job.printer
        record["printer_name"] = job.printer_name
        record["copies"] = job.copies
        record["job_id"] = job.job_id
        record["result"] = job.result
        record["status"] = card.status.text()
        record["status_tone"] = str(card.status.property("tone") or "")

    def _remember_print_cancel(self, card: PrintCard, text: str) -> None:
        """One note for the next model turn. A failed cancel says nothing."""
        self._sync_print_record(card)
        if not text.startswith("Cancelled job"):
            return
        name = card.job.printer_name or card.job.printer
        self._chat.owner_notes.append(
            OWNER_CANCELLED_JOB.format(job_id=card.job.job_id, printer_name=name)
        )

    def _show_confirm(self, action: str, path: str, goal: str) -> None:
        if action == TOOL_PRINT_DOCUMENT:
            self._show_print_card(path)
            return
        card = GrantCard(action, path, goal)
        card.decided.connect(self._chat.answer_confirm)
        card.decided.connect(lambda _yes, card=card: self._grant_decided(card))
        self._grant_cards.append(card)
        self._log.add_card(card)

    def _grant_decided(self, card: GrantCard) -> None:
        self._grant_lines.append(card.line)
        if card in self._grant_cards:
            self._grant_cards.remove(card)

    def _block_open_grants(self) -> None:
        """Stop answers an open grant card as Block; a settled card ignores it."""
        for card in list(self._grant_cards):
            card.block()

    # ---- model pill -------------------------------------------------------

    def _switch_provider(self, provider: str) -> None:
        if self._chat.busy or provider == self._chat.settings.provider:
            return
        label = GUI_PROVIDER_LABELS.get(provider, provider)
        if self._chat.settings.provider_locked:
            self._toast.show_message("The provider is fixed in .env.")
            return
        settings = copy_settings(self._chat.settings)
        settings.provider = provider
        problem = validate_settings(settings)
        if problem:
            self._toast.show_message(f"{label}: {problem}")
            self._open_settings()
            return
        self._chat.set_settings(settings)
        self._update_status()
        self._toast.show_message(self._chat.save_notice or f"Using {label}.")

    def _test_connection(self) -> None:
        self._toast.show_message(GUI_TEST_RUNNING)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            _ok, message, _models = check_connection(self._chat.settings)
        finally:
            QApplication.restoreOverrideCursor()
        self._toast.show_message(message)

    # ---- desk MCP, settings -----------------------------------------------

    def _refresh_mcp(self) -> None:
        running = desk_service().running()
        self._actions[GUI_ACTION_MCP].setText(
            GUI_MCP_STOP if running else GUI_MCP_START
        )
        self._rail.set_mcp_running(running)

    def _toggle_desk_mcp(self) -> None:
        service = desk_service()
        turning_on = not service.running()
        ok, message = service.start() if turning_on else service.stop()
        self._refresh_mcp()
        self._save_ui()
        if not ok:
            QMessageBox.warning(self, APP_NAME, message)

    def _notify_save(self) -> None:
        if self._chat.save_notice:
            self._toast.show_message(self._chat.save_notice)

    def _save_draft(self) -> None:
        if self._chat.busy:
            return
        self._save_chat_with_draft()
        self._reload_chats()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if not self._confirm_quit():
            event.ignore()
            return
        QApplication.instance().removeEventFilter(self)
        self._save_chat_with_draft()
        self._save_ui()
        super().closeEvent(event)

    def _open_settings(self) -> None:
        hub = self._hub_or_none()
        dialog = SettingsDialog(
            self._chat.settings,
            self,
            on_intensity=self._apply_glass_intensity,
            known_devices=hub.list_devices() if hub else None,
            glass_status=self._glass.status(),
        )
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        self._refresh_mcp()
        if not accepted:
            self._apply_glass_intensity(self._chat.settings.glass_intensity)
            return
        self._commit_settings(dialog.saved_settings(), dialog, hub)

    def _commit_settings(
        self,
        settings: AppSettings,
        dialog: SettingsDialog | None = None,
        hub: DeviceHub | None = None,
    ) -> None:
        """Save new settings, rebuild the chat context and refresh the window."""
        exposed_before = self._chat.settings.mcp_exposed_tools
        self._chat.set_settings(settings)
        if dialog is not None and hub is not None:
            dialog.devices_page.apply_to(hub)
        self._notify_save()
        if exposed_before != self._chat.settings.mcp_exposed_tools:
            self._restart_desk_mcp()
        self._apply_appearance()
        self._update_status()

    def _enable_section(self, section_id: str) -> None:
        """One click on a locked panel: switch its feature on, no restart."""
        feature = SECTION_FEATURES.get(section_id)
        if feature is None or getattr(self._chat.settings, feature.setting):
            return
        self._commit_settings(replace(self._chat.settings, **{feature.setting: True}))
        self._toast.show_message(feature.toast())

    def _restart_desk_mcp(self) -> None:
        """Re-read the exposed tools: the server reads them at start."""
        service = desk_service()
        if not service.running():
            return
        service.stop()
        service.start()
        self._refresh_mcp()

    # ---- chats ------------------------------------------------------------

    def _new_chat(self) -> None:
        if self._chat.busy:
            return
        self._leave_usage()
        self._close_viewer()
        self._save_chat_with_draft()
        self._chat.reset_chat()
        self._log.clear_messages()
        self._restore_draft()
        self._reload_chats()

    def _open_chat(self, session_id: str) -> None:
        if self._chat.busy:
            return
        loaded = load_chat(session_id, self._chat.scope.chats_root())
        if loaded is None:
            return
        self._leave_usage()
        self._close_viewer()
        self._save_chat_with_draft()
        self._chat.open_chat(loaded)
        self._log.replay(
            list(loaded.get("turns") or []),
            list(loaded.get("messages") or []),
        )
        self._show_empty(self._log.is_empty())
        self._restore_draft()
        self._reload_chats()

    def _save_chat_with_draft(self) -> None:
        """Stash the composer into the current chat, then write it."""
        self._draft_timer.stop()
        self._chat.set_draft(self._prompt.toPlainText(), list(self._pending))
        self._chat.save()

    def _restore_draft(self) -> None:
        """Fill the composer from the open chat; attachments that vanished drop."""
        draft = self._chat.draft()
        self._pending = [
            virtual
            for virtual in draft[DRAFT_ATTACHMENTS_KEY]
            if self._host_for(virtual) is not None
        ]
        self._refresh_chips()
        self._prompt.setPlainText(draft[DRAFT_TEXT_KEY])
        self._prompt.moveCursor(QTextCursor.MoveOperation.End)
        self._draft_timer.stop()

    def _current_id(self) -> str:
        return str(self._chat.session.get("id") or "")

    def _rename_current(self) -> None:
        self._rename_chat(self._current_id())

    def _delete_current(self) -> None:
        self._delete_chat(self._current_id())

    def _rename_chat(self, session_id: str) -> None:
        title, accepted = QInputDialog.getText(
            self, "Rename chat", "Title", text=self._chat_list.title_of(session_id)
        )
        if not accepted:
            return
        if session_id == self._current_id():
            apply_title(self._chat.session, title)
            self._chat.save()
        else:
            rename_chat(session_id, title, self._chat.chats_root)
        self._reload_chats()

    def _delete_chat(self, session_id: str) -> None:
        title = self._chat_list.title_of(session_id)
        answer = QMessageBox.question(self, APP_NAME, f"Delete chat “{title}”?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        delete_chat(session_id, self._chat.chats_root)
        if session_id == self._current_id() and not self._chat.busy:
            self._chat.reset_chat()
            self._log.clear_messages()
        self._reload_chats()

    def _reload_chats(self) -> None:
        self._chat_list.set_chats(
            list_chats(self._chat.scope.chats_root()), self._current_id()
        )

    def _export(self, render, extension: str) -> None:
        self._chat.session["messages"] = self._chat.messages
        title = str(self._chat.session.get("title") or NEW_CHAT_TITLE)
        file_filter = (
            GUI_EXPORT_FILTER_MARKDOWN if extension == "md" else GUI_EXPORT_FILTER_JSON
        )
        name = title.replace("/", "-").strip() or NEW_CHAT_TITLE
        path, _picked = QFileDialog.getSaveFileName(
            self, "Export chat", f"{name}.{extension}", file_filter
        )
        if not path:
            return
        try:
            Path(path).write_text(render(self._chat.session), encoding="utf-8")
        except OSError:
            self._toast.show_message(GUI_EXPORT_FAILED)
            return
        self._toast.show_message(GUI_EXPORT_DONE)

    def _export_usage(self, render, extension: str) -> None:
        """Save the calls the Usage page shows right now."""
        self._usage.reload()
        file_filter = (
            GUI_EXPORT_FILTER_CSV if extension == "csv" else GUI_EXPORT_FILTER_JSON
        )
        path, _picked = QFileDialog.getSaveFileName(
            self,
            GUI_EXPORT_USAGE_TITLE,
            f"usage-{self._usage.period()}.{extension}",
            file_filter,
        )
        if not path:
            return
        try:
            Path(path).write_text(render(self._usage.shown_records()), encoding="utf-8")
        except OSError:
            self._toast.show_message(GUI_EXPORT_FAILED)
            return
        self._toast.show_message(GUI_EXPORT_USAGE_DONE)

    # ---- workspaces -------------------------------------------------------

    def _new_workspace(self) -> None:
        wizard = WorkspaceWizard(self, self._chat.settings.translucency)
        if wizard.exec() != WorkspaceWizard.DialogCode.Accepted:
            return
        if wizard.created_path is None:
            return
        self._load_workspace(wizard.created_path)

    def _open_workspace(self) -> None:
        path, _picked = QFileDialog.getOpenFileName(
            self,
            "Open workspace",
            "",
            "Agentic workspace (*.agentic-workspace)",
        )
        if path:
            self._load_workspace(Path(path))

    def _leave_workspace(self) -> None:
        self._workspace_file = None
        self._apply_scope(global_scope())
        self._save_ui()

    def _load_workspace(self, path: Path) -> None:
        try:
            scope = load_workspace(path)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, APP_NAME, str(error))
            return
        self._workspace_file = path
        self._apply_scope(scope)
        self._save_ui()

    def _save_viewer_modes(self) -> None:
        self._viewer.modes.save(self._chat.settings)

    def _apply_scope(self, scope: RuntimeScope, reset_chat: bool = True) -> None:
        if reset_chat:
            self._save_chat_with_draft()
        self._chat.set_scope(scope)
        self._close_viewer()
        self._viewer = ViewerState(
            self._chat.store,
            self._hub_or_none(),
            self._viewer.trust,
            self._viewer.modes,
            self._save_viewer_modes,
        )
        use_catalog(scope.mcp_catalog())
        self.setWindowTitle(window_title(scope))
        self._actions[GUI_ACTION_LEAVE_WORKSPACE].setEnabled(scope.is_workspace)
        self._topbar.set_workspace(scope.workspace_name if scope.is_workspace else None)
        if reset_chat:
            self._chat.reset_chat()
            self._log.clear_messages()
            self._restore_draft()
        else:
            self._pending = []
            self._refresh_chips()
        self._refresh_mcp()
        self._reload_chats()

    def _remove_attachment(self, virtual: str) -> None:
        self._pending = [item for item in self._pending if item != virtual]
        self._refresh_chips()

    def _open_attachment(self, virtual: str) -> None:
        """Images and text open in the viewer; videos and the rest, in the OS."""
        host = self._host_for(virtual)
        if host is None:
            self._toast.show_message(GUI_ATTACH_CANT_OPEN)
            return
        if is_video_path(host):
            open_actions.open_host(host)
            return
        try:
            opened = self._viewer.open(virtual)
        except StorePathError:
            open_actions.open_host(host)
            return
        if opened.kind != FILE_BINARY:
            self._open_file(virtual)
            return
        self._viewer.close()
        open_actions.open_host(host)

    def _refresh_chips(self) -> None:
        items: list[tuple[str, Path | None]] = []
        for virtual in self._pending:
            items.append((virtual, self._host_for(virtual)))
        self._chips.set_items(items)
        self._composer.fit_to(self._column.content_height())

    def _host_for(self, virtual: str) -> Path | None:
        corpus = corpus_host(virtual)
        if corpus is not None:
            return corpus
        try:
            _path, host = self._chat.store.resolve(virtual)
        except StorePathError:
            return None
        if not host.is_file():
            return None
        return host


class _GuiListener(ChatListener):
    """Forward chat events from the worker thread to the window's signals."""

    def __init__(self, window: AgenticWindow) -> None:
        self._window = window

    def on_tool(
        self,
        name: str,
        arguments: Any,
        observation: str,
        attached_image: str | None,
    ) -> None:
        del attached_image
        self._window._tool.emit(name, arguments, observation)
        if name == TOOL_SHOW_INTERACTIVE:
            legacy = interactive_request(arguments, observation)
            if legacy is not None:
                self._window._legacy.emit(*legacy)
            return
        if name != TOOL_SHOW_WIDGET:
            return
        request = widget_request(arguments, observation)
        if request is not None:
            self._window._widget.emit(*request)

    def on_step(self, step: int, cost_usd: float) -> None:
        self._window._step.emit(step, cost_usd)

    def on_action(
        self,
        cost_usd: float,
        step_cost_usd: float,
        tool_names: list[str],
        text: str,
        total_tokens: int,
    ) -> None:
        del step_cost_usd, text
        self._window._action.emit(tool_names, total_tokens, cost_usd)

    def on_confirm(self, action: str, path: str, goal: str) -> None:
        self._window._confirm_request.emit(action, path, goal)

    def on_answer(self, result: AgentResult) -> None:
        self._window._answer.emit(result)

    def on_cancelled(self, result: AgentResult) -> None:
        self._window._cancelled.emit(result)

    def on_error(self, error: Exception) -> None:
        self._window._error.emit(error)


def _attachment_records(pending: list[str], host_for) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for virtual in pending:
        host = host_for(virtual)
        rows.append({"virtual": virtual, "host": str(host) if host else ""})
    return rows


def run_gui() -> None:
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontCreateNativeWidgetSiblings)
    app = QApplication.instance() or QApplication([])
    app.setApplicationName(APP_NAME)
    app.setStyleSheet(build_qss(TOKENS))
    install_tooltips(app)
    window = AgenticWindow()
    window.show()
    schedule_prewarm(window)
    raise SystemExit(app.exec())


def schedule_prewarm(window: AgenticWindow) -> bool:
    """Start the voice prewarm later, unless AGENTIC_NO_PREWARM is set."""
    if paint_debug.no_prewarm():
        return False
    paint_debug.log("schedule_prewarm")
    QTimer.singleShot(VOICE_PREWARM_DELAY_MS, window, window.prewarm_voice)
    return True
