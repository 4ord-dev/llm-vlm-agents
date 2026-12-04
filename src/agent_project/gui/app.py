"""Default Agentic window: chats, attachments, and workspaces."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from agent_project.agent import run_agent
from agent_project.attachments import (
    import_host_file,
    resolve_typed_image,
)
from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    APP_NAME,
    DEFAULT_TRACE_NAME,
    GUI_LOOK_AT_ATTACHED,
    GUI_MCP_START,
    GUI_MCP_STOP,
    GUI_SETTINGS_ACTION,
    GUI_SETTINGS_MENU,
    NEW_CHAT_TITLE,
    TOOL_SHOW_INTERACTIVE,
    TRACES_DIR_NAME,
)
from agent_project.gui.attach_bar import AttachStrip
from agent_project.gui.chat_view import ChatTranscript
from agent_project.gui.confirm_dialog import ConfirmDialog
from agent_project.gui.settings_dialog import SettingsDialog
from agent_project.gui.style import GLASS_QSS
from agent_project.gui.wizard import WorkspaceWizard
from agent_project.llm import OpenRouterClient
from agent_project.mcp_catalog import use_catalog
from agent_project.mcp_service import desk_service
from agent_project.mounts import Mount, Store, StorePathError
from agent_project.scope import RuntimeScope, global_scope
from agent_project.session import (
    chat_has_content,
    empty_session,
    list_chats,
    load_chat,
    note_prompt,
    save_chat,
)
from agent_project.settings import client_from_settings, load_settings
from agent_project.workspace import load_workspace, window_title

_ATTACH_FILTER = "All files (*.*);;Images (*.png *.jpg *.jpeg *.webp *.gif)"


class AgenticWindow(QMainWindow):
    """Glass chat window. One process, one workspace at a time."""

    _answer = Signal(str)
    _error = Signal(str)
    _confirm_request = Signal(str, str, str)
    _interactive = Signal(str, str)

    def __init__(self) -> None:
        super().__init__()
        self._scope = global_scope()
        self._settings = load_settings()
        self._client: OpenRouterClient | None = None
        self._store = self._store_with_settings()
        self._session = empty_session()
        self._messages: list[dict] = []
        self._gate = ConfirmationGate()
        self._pending: list[str] = []
        self._busy = False
        self._active_goal = ""
        self._confirm_yes = False
        self._confirm_event = threading.Event()
        self._answer.connect(self._show_answer)
        self._error.connect(self._show_error)
        self._confirm_request.connect(self._show_confirm)
        self._interactive.connect(self._show_interactive)
        self._turn_interactive: list[dict[str, str]] = []
        use_catalog(self._scope.mcp_catalog())
        self._build()
        self._apply_scope(self._scope, reset_chat=False)

    def _build(self) -> None:
        self.setWindowTitle(APP_NAME)
        self.resize(1100, 720)
        root = QSplitter(Qt.Orientation.Horizontal)
        side = QFrame()
        side.setObjectName("sidebar")
        side_layout = QVBoxLayout(side)
        self._chats = QListWidget()
        self._chats.itemClicked.connect(self._open_listed)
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
        self._prompt = QLineEdit()
        self._prompt.setPlaceholderText("Ask Agentic… /data/photo.png attaches")
        self._prompt.returnPressed.connect(self._send)
        attach = QPushButton("Attachment")
        attach.clicked.connect(self._attach)
        composer.addWidget(self._prompt, 1)
        composer.addWidget(attach)
        chat_layout.addWidget(self._log, 1)
        chat_layout.addWidget(self._chips)
        chat_layout.addLayout(composer)
        root.addWidget(side)
        root.addWidget(chat)
        root.setStretchFactor(0, 0)
        root.setStretchFactor(1, 1)
        self.setCentralWidget(root)
        self.setStatusBar(QStatusBar())
        self._menus()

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
        if not path:
            return
        try:
            virtual = import_host_file(self._scope, Path(path))
        except StorePathError as error:
            QMessageBox.warning(self, APP_NAME, str(error))
            return
        if virtual not in self._pending:
            self._pending.append(virtual)
        self._refresh_chips()

    def _send(self) -> None:
        typed = self._prompt.text().strip()
        pending = list(self._pending)
        if self._busy or (not typed and not pending):
            return
        if not typed:
            typed = GUI_LOOK_AT_ATTACHED
        attached = list(pending)
        for token in typed.split():
            if not token.startswith("/"):
                continue
            try:
                virtual = resolve_typed_image(self._store, token)
            except StorePathError:
                continue
            if virtual not in attached:
                attached.append(virtual)
        previews = [(path, self._host_for(path)) for path in pending]
        self._pending = []
        self._refresh_chips()
        self._prompt.clear()
        self._log.add_user(typed, previews)
        self._busy = True
        self._active_goal = typed
        self._turn_interactive = []
        note_prompt(self._session)
        thread = threading.Thread(
            target=self._run, args=(typed, attached, pending), daemon=True
        )
        thread.start()

    def _run(
        self, goal: str, attached: list[str], pending: list[str]
    ) -> None:
        try:
            client = self._model()
            result = run_agent(
                goal,
                client,
                self._store,
                attached_images=attached,
                messages=self._messages,
                gate=self._gate,
                ask_confirm=self._ask_confirm,
                reporter=_GuiReporter(self),
                trace_path=self._scope.config_root
                / TRACES_DIR_NAME
                / DEFAULT_TRACE_NAME,
            )
            self._session["messages"] = self._messages
            turns = list(self._session.get("turns") or [])
            turns.append(
                {
                    "goal": goal,
                    "answer": result.answer,
                    "attachments": _attachment_records(pending, self._host_for),
                    "interactive": list(self._turn_interactive),
                }
            )
            self._session["turns"] = turns
            if chat_has_content(self._session):
                save_chat(self._session, self._scope.chats_root())
            self._answer.emit(result.answer)
        except Exception as error:
            self._error.emit(str(error))

    def _show_answer(self, text: str) -> None:
        self._log.add_agent(text)
        self._busy = False
        self._reload_chats()

    def _show_error(self, text: str) -> None:
        QMessageBox.warning(self, APP_NAME, text)
        self._busy = False

    def _ask_confirm(self, action: str, path: str) -> bool:
        self._confirm_event.clear()
        self._confirm_yes = False
        self._confirm_request.emit(action, path, self._active_goal)
        self._confirm_event.wait()
        return self._confirm_yes

    def _show_interactive(self, title: str, code: str) -> None:
        if not code:
            return
        self._turn_interactive.append({"title": title, "code": code})
        self._log.add_interactive(title, code)

    def _show_confirm(self, action: str, path: str, goal: str) -> None:
        dialog = ConfirmDialog(action, path, goal, self)
        self._confirm_yes = dialog.exec() == QDialog.DialogCode.Accepted
        self._confirm_event.set()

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
        dialog = SettingsDialog(self._settings, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._settings = dialog.saved_settings()
        self._client = None
        self._store = self._store_with_settings()

    def _model(self) -> OpenRouterClient:
        if self._client is None:
            self._client = client_from_settings(self._settings)
        return self._client

    def _new_chat(self) -> None:
        if chat_has_content(self._session):
            save_chat(self._session, self._scope.chats_root())
        self._session = empty_session()
        self._messages = []
        self._gate = ConfirmationGate()
        self._log.clear_messages()
        self._reload_chats()

    def _open_listed(self, item: QListWidgetItem) -> None:
        session_id = item.data(Qt.ItemDataRole.UserRole)
        loaded = load_chat(str(session_id), self._scope.chats_root())
        if loaded is None:
            return
        if chat_has_content(self._session):
            save_chat(self._session, self._scope.chats_root())
        self._session = loaded
        self._messages = list(loaded.get("messages") or [])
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
        if reset_chat and chat_has_content(self._session):
            save_chat(self._session, self._scope.chats_root())
        self._scope = scope
        self._store = self._store_with_settings()
        self._client = None
        use_catalog(scope.mcp_catalog())
        self.setWindowTitle(window_title(scope))
        self._leave_action.setVisible(scope.is_workspace)
        self._pending = []
        self._refresh_chips()
        if reset_chat:
            self._session = empty_session()
            self._messages = []
            self._gate = ConfirmationGate()
            self._log.clear_messages()
        self._reload_chats()

    def _reload_chats(self) -> None:
        self._chats.clear()
        for chat in list_chats(self._scope.chats_root()):
            item = QListWidgetItem(str(chat.get("title") or NEW_CHAT_TITLE))
            item.setData(Qt.ItemDataRole.UserRole, chat["id"])
            self._chats.addItem(item)

    def _remove_attachment(self, virtual: str) -> None:
        self._pending = [item for item in self._pending if item != virtual]
        self._refresh_chips()

    def _refresh_chips(self) -> None:
        items: list[tuple[str, Path | None]] = []
        for virtual in self._pending:
            items.append((virtual, self._host_for(virtual)))
        self._chips.set_items(items)

    def _store_with_settings(self) -> Store:
        base = self._scope.store()
        extra: list[Mount] = []
        known = set(base.virtual_roots)
        for item in self._settings.mounts:
            if item.virtual in known:
                continue
            extra.append(Mount(item.virtual, Path(item.host)))
        if not extra:
            return base
        mounts = list(base._mounts) + extra
        return Store(mounts, hidden_roots=base._hidden_roots)

    def _host_for(self, virtual: str) -> Path | None:
        try:
            _path, host = self._store.resolve(virtual)
        except StorePathError:
            return None
        if not host.is_file():
            return None
        return host


class _GuiReporter:
    def __init__(self, window: AgenticWindow) -> None:
        self._window = window

    def report_context(self, step: int, cost_usd: float, messages: list) -> None:
        del step, cost_usd, messages

    def report_action(
        self, cost_usd: float, step_cost_usd: float, result: dict
    ) -> None:
        del cost_usd, step_cost_usd, result

    def report_tool(
        self,
        name: str,
        arguments: Any,
        observation: str,
        attached_image: str | None,
    ) -> None:
        del observation, attached_image
        if name != TOOL_SHOW_INTERACTIVE:
            return
        raw: Any = arguments
        if isinstance(raw, str):
            try:
                raw = json.loads(raw or "{}")
            except json.JSONDecodeError:
                return
        if not isinstance(raw, dict):
            return
        title = str(raw.get("title") or "Interactive")
        code = str(raw.get("code") or "")
        self._window._interactive.emit(title, code)

    def report_stop(self, reason: str, steps: int, cost_usd: float) -> None:
        del reason, steps, cost_usd


def _attachment_records(
    pending: list[str], host_for
) -> list[dict[str, str]]:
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
