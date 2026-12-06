"""Default Agentic window: chats, attachments, and workspaces."""

from __future__ import annotations

import time
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QAction, QImage, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from agent_project.agent import AgentResult
from agent_project.attachments import (
    import_host_file,
    resolve_typed_image,
)
from agent_project.chat_controller import ChatController, ChatListener
from agent_project.consts import (
    APP_NAME,
    GUI_LOOK_AT_ATTACHED,
    GUI_MCP_START,
    GUI_MCP_STOP,
    GUI_PASTED_IMAGE_NAME,
    GUI_SEND_LABEL,
    GUI_SETTINGS_ACTION,
    GUI_SETTINGS_MENU,
    GUI_STEPS_TICK_MS,
    GUI_STOP_LABEL,
    NEW_CHAT_TITLE,
    TOOL_SHOW_INTERACTIVE,
    TOOL_SHOW_WIDGET,
)
from agent_project.corpus_tool import corpus_host
from agent_project.errors import is_settings_problem
from agent_project.gui import open_actions
from agent_project.gui.activity import ActivityPanel
from agent_project.gui.attach_bar import AttachStrip
from agent_project.gui.chat_view import ChatTranscript
from agent_project.gui.citations import PreviewDialog
from agent_project.gui.composer import Composer
from agent_project.gui.confirm_dialog import ConfirmDialog
from agent_project.gui.error_bubble import ErrorBubble
from agent_project.gui.settings_dialog import SettingsDialog
from agent_project.gui.style import GLASS_QSS
from agent_project.gui.toast import Toast
from agent_project.gui.voice_control import VoiceControl
from agent_project.gui.wizard import WorkspaceWizard
from agent_project.interactive import interactive_request
from agent_project.mcp_catalog import use_catalog
from agent_project.mcp_service import desk_service
from agent_project.mounts import StorePathError
from agent_project.open_targets import OpenTargetError, resolve_for_open
from agent_project.scope import RuntimeScope, global_scope
from agent_project.session import (
    apply_title,
    delete_chat,
    list_chats,
    load_chat,
    rename_chat,
)
from agent_project.settings import load_settings
from agent_project.status_line import format_status
from agent_project.widget_check import widget_request
from agent_project.workspace import load_workspace, window_title

_ATTACH_FILTER = "All files (*.*);;Images (*.png *.jpg *.jpeg *.webp *.gif)"


class AgenticWindow(QMainWindow):
    """Glass chat window. One process, one workspace at a time."""

    _answer = Signal(object)
    _error = Signal(object)
    _step = Signal(int, float)
    _action = Signal(list, int, float)
    _tool = Signal(str, object, str)
    _confirm_request = Signal(str, str, str)
    _widget = Signal(str, object)
    _legacy = Signal(str, str)

    def __init__(self) -> None:
        super().__init__()
        self._chat = ChatController(_GuiListener(self), global_scope(), load_settings())
        self._pending: list[str] = []
        self._active_goal = ""
        self._active_attachments: list[dict[str, str]] = []
        self._active_images: list[str] = []
        self._activity: ActivityPanel | None = None
        self._run_started = 0.0
        self._run_step = 0
        self._run_tokens = 0
        self._run_cost = 0.0
        self._error_bubble: ErrorBubble | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(GUI_STEPS_TICK_MS)
        self._timer.timeout.connect(self._tick)
        self._step.connect(self._show_step)
        self._action.connect(self._show_action)
        self._tool.connect(self._show_tool)
        self._answer.connect(self._show_answer)
        self._error.connect(self._show_error)
        self._confirm_request.connect(self._show_confirm)
        self._widget.connect(self._show_widget)
        self._legacy.connect(self._show_legacy)
        self._turn_widgets: list[dict] = []
        use_catalog(self._chat.scope.mcp_catalog())
        self._voice = VoiceControl(self)
        self._build()
        self._voice.heard.connect(self._prompt.insertPlainText)
        self._voice.failed.connect(self.statusBar().showMessage)
        self._apply_scope(self._chat.scope, reset_chat=False)

    def _build(self) -> None:
        self.setWindowTitle(APP_NAME)
        self.resize(1100, 720)
        root = QSplitter(Qt.Orientation.Horizontal)
        side = QFrame()
        side.setObjectName("sidebar")
        side_layout = QVBoxLayout(side)
        self._chats = QListWidget()
        self._chats.itemClicked.connect(self._open_listed)
        self._chats.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._chats.customContextMenuRequested.connect(self._chat_menu)
        new_chat = QPushButton("New chat")
        new_chat.clicked.connect(self._new_chat)
        side_layout.addWidget(self._chats, 1)
        side_layout.addWidget(new_chat)
        chat = QWidget()
        chat_layout = QVBoxLayout(chat)
        self._log = ChatTranscript()
        self._chips = AttachStrip()
        self._chips.removed.connect(self._remove_attachment)
        composer = QHBoxLayout()
        self._prompt = Composer()
        self._prompt.setPlaceholderText(
            "Ask Agentic… Enter sends, Shift+Enter adds a line"
        )
        self._prompt.submitted.connect(self._send)
        self._prompt.image_pasted.connect(self._paste_image)
        attach = QPushButton("Attachment")
        attach.clicked.connect(self._attach)
        self._send_button = QPushButton(GUI_SEND_LABEL)
        self._send_button.clicked.connect(self._send_or_stop)
        composer.addWidget(self._prompt, 1)
        composer.addWidget(attach)
        composer.addWidget(self._voice.mic_button)
        composer.addWidget(self._send_button)
        chat_layout.addWidget(self._log, 1)
        chat_layout.addWidget(self._chips)
        chat_layout.addLayout(composer)
        root.addWidget(side)
        root.addWidget(chat)
        root.setStretchFactor(0, 0)
        root.setStretchFactor(1, 1)
        self.setCentralWidget(root)
        self.setStatusBar(QStatusBar())
        self.setAcceptDrops(True)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self._stop)
        self._log.citation_opened.connect(self._open_citation)
        self._log.tooltip_for = self._citation_tooltip
        self._toast = Toast(self)
        self._log.retry_requested.connect(self._retry)
        self._log.settings_requested.connect(self._open_settings)
        self._log.widget_fix_requested.connect(self._ask_widget_fix)
        self._menus()
        self._update_status()

    def _menus(self) -> None:
        agentic = self.menuBar().addMenu("Agentic")
        agentic.addAction("New chat", self._new_chat)
        agentic.addSeparator()
        agentic.addAction("New workspace", self._new_workspace)
        agentic.addAction("Open workspace…", self._open_workspace)
        self._leave_action = QAction("Leave workspace", self)
        self._leave_action.triggered.connect(self._leave_workspace)
        agentic.addSeparator()
        agentic.addAction(self._leave_action)
        self._mcp_action = QAction(GUI_MCP_START, self)
        self._mcp_action.setMenuRole(QAction.MenuRole.NoRole)
        self._mcp_action.triggered.connect(self._toggle_desk_mcp)
        agentic.addSeparator()
        agentic.addAction(self._mcp_action)
        agentic.addSeparator()
        agentic.addAction(self._voice.speak_action)
        agentic.aboutToShow.connect(self._refresh_mcp_action)
        edit = self.menuBar().addMenu("Edit")
        for title, seq, slot in (
            ("Cut", QKeySequence.StandardKey.Cut, self._edit_cut),
            ("Copy", QKeySequence.StandardKey.Copy, self._edit_copy),
            ("Paste", QKeySequence.StandardKey.Paste, self._edit_paste),
            ("Select all", QKeySequence.StandardKey.SelectAll, self._edit_select_all),
        ):
            action = QAction(title, self)
            action.setShortcut(seq)
            action.triggered.connect(slot)
            edit.addAction(action)
        settings_menu = self.menuBar().addMenu(GUI_SETTINGS_MENU)
        settings_menu.menuAction().setMenuRole(QAction.MenuRole.NoRole)
        open_settings = QAction(GUI_SETTINGS_ACTION, self)
        open_settings.setMenuRole(QAction.MenuRole.NoRole)
        open_settings.setShortcut(QKeySequence.StandardKey.Preferences)
        open_settings.triggered.connect(self._open_settings)
        settings_menu.addAction(open_settings)

    def _edit_cut(self) -> None:
        self._prompt.cut()

    def _edit_copy(self) -> None:
        self._prompt.copy()

    def _edit_paste(self) -> None:
        self._prompt.paste()

    def _edit_select_all(self) -> None:
        self._prompt.selectAll()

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

    def _paste_image(self, image: QImage) -> None:
        with TemporaryDirectory() as folder:
            target = Path(folder) / GUI_PASTED_IMAGE_NAME
            if image.save(str(target)):
                self._attach_path(target)

    def dragEnterEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802
        for url in event.mimeData().urls():
            if url.isLocalFile():
                self._attach_path(Path(url.toLocalFile()))
        event.acceptProposedAction()

    def _send_or_stop(self) -> None:
        if self._chat.busy:
            self._stop()
            return
        self._send()

    def _stop(self) -> None:
        if self._chat.busy:
            self._chat.cancel()

    def _send(self) -> None:
        typed = self._prompt.text()
        pending = list(self._pending)
        if self._chat.busy or (not typed and not pending):
            return
        if not typed:
            typed = GUI_LOOK_AT_ATTACHED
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
        self._log.add_user(typed, previews)
        self._active_goal = typed
        self._active_attachments = _attachment_records(pending, self._host_for)
        self._active_images = attached
        self._start_run()

    def _retry(self) -> None:
        if self._chat.busy or not self._active_goal:
            return
        if self._error_bubble is not None:
            self._error_bubble.deleteLater()
            self._error_bubble = None
        self._start_run()

    def _start_run(self) -> None:
        self._turn_widgets = []
        self._activity = self._log.add_activity()
        self._run_started = time.monotonic()
        self._run_step = 0
        self._run_tokens = 0
        self._run_cost = 0.0
        self._set_busy(True)
        self._chat.start(self._active_goal, self._active_images)

    def _set_busy(self, busy: bool) -> None:
        self._prompt.setEnabled(not busy)
        self._send_button.setText(GUI_STOP_LABEL if busy else GUI_SEND_LABEL)
        self._send_button.setObjectName("stop" if busy else "")
        self._send_button.style().unpolish(self._send_button)
        self._send_button.style().polish(self._send_button)
        if busy:
            self._timer.start()
            return
        self._timer.stop()
        self._prompt.setFocus()
        self._update_status()

    def _elapsed(self) -> float:
        return time.monotonic() - self._run_started

    def _tick(self) -> None:
        if self._activity is not None:
            self._activity.refresh(self._elapsed())
        self._update_status()

    def _update_status(self) -> None:
        provider, model = self._chat.model_label
        busy = self._chat.busy
        self.statusBar().showMessage(
            format_status(
                provider,
                model,
                self._run_step if busy else 0,
                self._run_tokens if busy else 0,
                self._run_cost if busy else 0.0,
                self._elapsed() if busy else None,
            )
        )

    def _show_step(self, step: int, cost_usd: float) -> None:
        self._run_step = step
        self._run_cost = cost_usd
        if self._activity is not None:
            self._activity.refresh(self._elapsed(), step)
        self._update_status()

    def _show_action(self, names: list, tokens: int, cost_usd: float) -> None:
        self._run_tokens = tokens
        self._run_cost = cost_usd
        if self._activity is not None:
            self._activity.add_calls([str(name) for name in names])
        self._update_status()

    def _show_tool(self, name: str, arguments: Any, observation: str) -> None:
        if self._activity is not None:
            self._activity.finish_call(name, arguments, observation)

    def _finish_run(self, steps: int) -> None:
        if self._activity is not None:
            self._activity.finish(steps, self._elapsed())
            self._activity = None
        self._set_busy(False)

    def _show_answer(self, result: AgentResult) -> None:
        self._finish_run(result.steps)
        turns = list(self._chat.session.get("turns") or [])
        turns.append(
            {
                "goal": self._active_goal,
                "answer": result.answer,
                "cited": list(result.cited_paths),
                "image_fields": list(result.image_fields),
                "attachments": self._active_attachments,
                "interactive": list(self._turn_widgets),
            }
        )
        self._chat.session["turns"] = turns
        self._chat.save()
        self._log.add_agent(result.answer, result.cited_paths, result.image_fields)
        self._voice.speak_answer(result.answer)
        self._reload_chats()

    def _show_error(self, error: Exception) -> None:
        self._finish_run(self._run_step)
        self._error_bubble = self._log.add_error(str(error), is_settings_problem(error))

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

    def _chat_menu(self, position) -> None:
        item = self._chats.itemAt(position)
        if item is None:
            return
        menu = QMenu(self)
        menu.addAction("Rename…", lambda: self._rename_chat(item))
        menu.addAction("Delete", lambda: self._delete_chat(item))
        menu.exec(self._chats.viewport().mapToGlobal(position))

    def _rename_chat(self, item: QListWidgetItem) -> None:
        session_id = str(item.data(Qt.ItemDataRole.UserRole))
        title, accepted = QInputDialog.getText(
            self, "Rename chat", "Title", text=item.text()
        )
        if not accepted:
            return
        if session_id == self._chat.session.get("id"):
            apply_title(self._chat.session, title)
            self._chat.save()
        else:
            rename_chat(session_id, title, self._chat.chats_root)
        self._reload_chats()

    def _delete_chat(self, item: QListWidgetItem) -> None:
        answer = QMessageBox.question(self, APP_NAME, f"Delete chat “{item.text()}”?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        session_id = str(item.data(Qt.ItemDataRole.UserRole))
        delete_chat(session_id, self._chat.chats_root)
        if session_id == self._chat.session.get("id") and not self._chat.busy:
            self._chat.reset_chat()
            self._log.clear_messages()
        self._reload_chats()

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

    def _show_confirm(self, action: str, path: str, goal: str) -> None:
        dialog = ConfirmDialog(action, path, goal, self)
        self._chat.answer_confirm(dialog.exec() == QDialog.DialogCode.Accepted)

    def _refresh_mcp_action(self) -> None:
        running = desk_service().running()
        self._mcp_action.setText(GUI_MCP_STOP if running else GUI_MCP_START)

    def _toggle_desk_mcp(self) -> None:
        service = desk_service()
        turning_on = not service.running()
        ok, message = service.start() if turning_on else service.stop()
        self._refresh_mcp_action()
        if not ok:
            QMessageBox.warning(self, APP_NAME, message)

    def _open_settings(self) -> None:
        dialog = SettingsDialog(self._chat.settings, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._chat.set_settings(dialog.saved_settings())
        self._update_status()

    def _new_chat(self) -> None:
        if self._chat.busy:
            return
        self._chat.save()
        self._chat.reset_chat()
        self._log.clear_messages()
        self._reload_chats()

    def _open_listed(self, item: QListWidgetItem) -> None:
        if self._chat.busy:
            return
        session_id = item.data(Qt.ItemDataRole.UserRole)
        loaded = load_chat(str(session_id), self._chat.scope.chats_root())
        if loaded is None:
            return
        self._chat.save()
        self._chat.open_chat(loaded)
        self._log.replay(
            list(loaded.get("turns") or []),
            list(loaded.get("messages") or []),
        )

    def _new_workspace(self) -> None:
        wizard = WorkspaceWizard(self)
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
        self._apply_scope(global_scope())

    def _load_workspace(self, path: Path) -> None:
        try:
            scope = load_workspace(path)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, APP_NAME, str(error))
            return
        self._apply_scope(scope)

    def _apply_scope(self, scope: RuntimeScope, reset_chat: bool = True) -> None:
        if reset_chat:
            self._chat.save()
        self._chat.set_scope(scope)
        use_catalog(scope.mcp_catalog())
        self.setWindowTitle(window_title(scope))
        self._leave_action.setVisible(scope.is_workspace)
        self._pending = []
        self._refresh_chips()
        if reset_chat:
            self._chat.reset_chat()
            self._log.clear_messages()
        self._reload_chats()

    def _reload_chats(self) -> None:
        self._chats.clear()
        for chat in list_chats(self._chat.scope.chats_root()):
            item = QListWidgetItem(str(chat.get("title") or NEW_CHAT_TITLE))
            item.setData(Qt.ItemDataRole.UserRole, chat["id"])
            self._chats.addItem(item)
            if chat["id"] == self._chat.session.get("id"):
                self._chats.setCurrentItem(item)

    def _remove_attachment(self, virtual: str) -> None:
        self._pending = [item for item in self._pending if item != virtual]
        self._refresh_chips()

    def _refresh_chips(self) -> None:
        items: list[tuple[str, Path | None]] = []
        for virtual in self._pending:
            items.append((virtual, self._host_for(virtual)))
        self._chips.set_items(items)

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
        self._window._answer.emit(result)

    def on_error(self, error: Exception) -> None:
        self._window._error.emit(error)


def _attachment_records(pending: list[str], host_for) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for virtual in pending:
        host = host_for(virtual)
        rows.append({"virtual": virtual, "host": str(host) if host else ""})
    return rows


def run_gui() -> None:
    app = QApplication.instance() or QApplication([])
    app.setApplicationName(APP_NAME)
    app.setStyleSheet(GLASS_QSS)
    window = AgenticWindow()
    window.show()
    raise SystemExit(app.exec())
