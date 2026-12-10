"""UI-agnostic chat engine shared by the TUI and the GUI.

It owns the conversation (session, messages, confirmation gate), builds the
store and model client, and runs each turn on a worker thread. The UI gets
events through a ChatListener; its methods run on the worker thread, so a UI
must marshal them to its own thread.
"""

import threading
from pathlib import Path
from typing import Any

from agent_project.agent import AgentResult, run_agent
from agent_project.bluetooth.context import BluetoothContext
from agent_project.bluetooth.factory import bluetooth_service
from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    CAPABILITY_AUTO,
    CAPABILITY_YES,
    DEFAULT_TRACE_NAME,
    DRAFT_ATTACHMENTS_KEY,
    DRAFT_TEXT_KEY,
    SESSION_DRAFT_KEY,
    STOP_CANCELLED,
    TRACES_DIR_NAME,
)
from agent_project.devices.backends.base import BackendError
from agent_project.devices.context import DeviceContext
from agent_project.devices.factory import device_hub
from agent_project.llm import ModelClient
from agent_project.mounts import Mount, Store
from agent_project.policy import PolicyState
from agent_project.ports.context import PortsContext
from agent_project.ports.factory import ports_backend
from agent_project.printing.context import PrintContext
from agent_project.printing.spool import print_spool
from agent_project.scope import RuntimeScope
from agent_project.session import (
    chat_has_content,
    clean_draft,
    delete_chat,
    empty_session,
    note_prompt,
    save_chat,
)
from agent_project.settings import AppSettings, client_from_settings, endpoint_of
from agent_project.settings_store import save_settings
from agent_project.usage_log import set_workspace


def _single_action(setting: str, has_images: bool) -> bool:
    """One tool call per step: always on `yes`, never on `no`, image turns on `auto`."""
    if setting == CAPABILITY_YES:
        return True
    return setting == CAPABILITY_AUTO and has_images


class ChatListener:
    """Receives run events. Override what the UI needs; the rest is ignored."""

    def on_step(self, step: int, cost_usd: float) -> None:
        """A model call is about to start."""

    def on_action(
        self,
        cost_usd: float,
        step_cost_usd: float,
        tool_names: list[str],
        text: str,
        total_tokens: int,
    ) -> None:
        """The model answered with text and/or tool calls (tokens so far)."""

    def on_tool(
        self,
        name: str,
        arguments: Any,
        observation: str,
        attached_image: str | None,
    ) -> None:
        """A tool finished."""

    def on_confirm(self, action: str, path: str, goal: str) -> None:
        """Ask the owner; reply with ChatController.answer_confirm(bool)."""

    def on_answer(self, result: AgentResult) -> None:
        """The run ended with an answer or a limit stop."""

    def on_error(self, error: Exception) -> None:
        """The run failed before it could finish."""

    def on_cancelled(self, result: AgentResult) -> None:
        """The owner cancelled the run."""


class _Reporter:
    """Adapts the agent loop's reporter protocol to a ChatListener."""

    def __init__(self, listener: ChatListener) -> None:
        self._listener = listener
        self._tokens = 0

    def report_context(
        self, step: int, cost_usd: float, messages: list[dict[str, Any]]
    ) -> None:
        del messages
        self._listener.on_step(step, cost_usd)

    def report_action(
        self, cost_usd: float, step_cost_usd: float, result: dict[str, Any]
    ) -> None:
        names = [call.get("name") or "tool" for call in result.get("tool_calls") or []]
        text = result.get("text") or ""
        usage = result.get("usage") or {}
        self._tokens += int(usage.get("prompt_tokens") or 0)
        self._tokens += int(usage.get("completion_tokens") or 0)
        self._listener.on_action(cost_usd, step_cost_usd, names, text, self._tokens)

    def report_tool(
        self,
        name: str,
        arguments: Any,
        observation: str,
        attached_image: str | None,
    ) -> None:
        self._listener.on_tool(name, arguments, observation, attached_image)

    def report_stop(self, reason: str, steps: int, cost_usd: float) -> None:
        del reason, steps, cost_usd


class ChatController:
    """Conversation state plus a cancellable, one-at-a-time turn runner."""

    def __init__(
        self,
        listener: ChatListener,
        scope: RuntimeScope,
        settings: AppSettings,
        trace_path: Path | None = None,
        client: ModelClient | None = None,
    ) -> None:
        self._listener = listener
        self._trace_override = trace_path
        self._client = client
        self._settings = settings
        self._scope = scope
        self._publish_workspace()
        self._store = self._build_store()
        self._busy = False
        self.save_notice = ""
        self._cancel = threading.Event()
        self._confirm_event = threading.Event()
        self._confirm_yes = False
        self._goal = ""
        self.session = empty_session()
        self.messages: list[dict[str, Any]] = []
        self.owner_notes: list[str] = []
        self.gate = ConfirmationGate()

    @property
    def scope(self) -> RuntimeScope:
        return self._scope

    @property
    def settings(self) -> AppSettings:
        return self._settings

    @property
    def store(self) -> Store:
        return self._store

    @property
    def model_label(self) -> tuple[str, str]:
        """(provider, model) of the current settings."""
        return self._settings.provider, endpoint_of(self._settings)[2]

    @property
    def busy(self) -> bool:
        return self._busy

    @property
    def chats_root(self) -> Path:
        return self._scope.chats_root()

    @property
    def trace_path(self) -> Path:
        return self._trace_override or (
            self._scope.config_root / TRACES_DIR_NAME / DEFAULT_TRACE_NAME
        )

    def _device_context(self) -> DeviceContext | None:
        """The hub and permission level, or None while the feature is off."""
        if not self._settings.feature_devices:
            return None
        try:
            hub = device_hub()
        except BackendError:
            return None
        return DeviceContext(hub, self._settings.device_permission)

    def _ports_context(self) -> PortsContext | None:
        """The ports backend and permission level, or None while off."""
        if not self._settings.feature_ports:
            return None
        return PortsContext(ports_backend(), self._settings.device_permission)

    def _bluetooth_context(self) -> BluetoothContext | None:
        """The Bluetooth service and permission level, or None while off."""
        if not self._settings.feature_bluetooth:
            return None
        return BluetoothContext(bluetooth_service(), self._settings.device_permission)

    def _print_context(self) -> PrintContext:
        """The shared spool and the owner's printing setting."""
        return PrintContext(print_spool(), self._settings.print_permission)

    def _publish_workspace(self) -> None:
        """Tell the usage log which workspace the next model call belongs to."""
        directory = self._scope.workspace_dir
        set_workspace("" if directory is None else str(directory.resolve()))

    def set_scope(self, scope: RuntimeScope) -> None:
        self._scope = scope
        self._publish_workspace()
        self._trace_override = None
        self._store = self._build_store()
        self._client = None

    def set_settings(self, settings: AppSettings) -> None:
        """Use new settings and write them to settings.json."""
        self._settings = settings
        self.save_notice = save_settings(settings)
        self._store = self._build_store()
        self._client = None

    def reset_chat(self) -> None:
        """Start an empty chat with a fresh confirmation gate."""
        self.session = empty_session()
        self.messages = []
        self.gate = ConfirmationGate()

    def open_chat(self, loaded: dict[str, Any]) -> None:
        """Continue a saved chat."""
        self.session = loaded
        self.messages = list(loaded.get("messages") or [])
        self.gate = ConfirmationGate()

    def set_draft(self, text: str, attachments: list[str]) -> None:
        """Remember what is typed in the composer for this chat."""
        self.session[SESSION_DRAFT_KEY] = clean_draft(
            {DRAFT_TEXT_KEY: text, DRAFT_ATTACHMENTS_KEY: attachments}
        )

    def draft(self) -> dict[str, Any]:
        return clean_draft(self.session.get(SESSION_DRAFT_KEY))

    def save(self, title_hint: str = "") -> bool:
        """Write the chat if it has content or a goal just started.

        Return whether it was written.
        """
        self.session["messages"] = self.messages
        if not title_hint and not chat_has_content(self.session):
            delete_chat(str(self.session.get("id") or ""), self.chats_root)
            return False
        save_chat(self.session, self.chats_root, title_hint)
        return True

    def start(
        self, goal: str, images: list[str] | None = None
    ) -> threading.Thread | None:
        """Run one turn on a worker thread. None while a turn is running."""
        if self._busy:
            return None
        self._busy = True
        thread = threading.Thread(
            target=self.run_turn, args=(goal, images), daemon=True
        )
        thread.start()
        return thread

    def run_turn(self, goal: str, images: list[str] | None = None) -> None:
        """Run one turn on the calling thread and report to the listener."""
        self._busy = True
        self._cancel.clear()
        self._goal = goal
        owner_note = "\n".join(self.owner_notes)
        self.owner_notes.clear()
        note_prompt(self.session)
        mark = len(self.messages)
        try:
            result = run_agent(
                goal,
                self._model(),
                self._store,
                trace_path=self.trace_path,
                attached_images=images or [],
                messages=self.messages,
                gate=self.gate,
                policy=PolicyState(
                    allow_interactive=self._settings.allow_interactive,
                    devices=self._device_context(),
                    ports=self._ports_context(),
                    bluetooth=self._bluetooth_context(),
                    printing=self._print_context(),
                    documents=True,
                ),
                single_action=_single_action(
                    self._settings.single_action, bool(images)
                ),
                ask_confirm=self._ask_confirm,
                owner_note=owner_note,
                reporter=_Reporter(self._listener),
                should_stop=self._cancel.is_set,
            )
        except Exception as error:  # noqa: BLE001 - every failure goes to the UI
            del self.messages[mark:]  # a retry must not stack a second goal
            self._busy = False
            self._listener.on_error(error)
            return
        self._busy = False
        if result.stop_reason == STOP_CANCELLED:
            self._listener.on_cancelled(result)
            return
        self._listener.on_answer(result)

    def cancel(self) -> None:
        """Stop after the current model call; a pending confirmation is denied."""
        self._cancel.set()
        self.answer_confirm(False)

    def answer_confirm(self, yes: bool) -> None:
        """Owner's reply to ChatListener.on_confirm."""
        self._confirm_yes = yes
        self._confirm_event.set()

    def _ask_confirm(self, action: str, path: str) -> bool:
        self._confirm_event.clear()
        self._confirm_yes = False
        self._listener.on_confirm(action, path, self._goal)
        self._confirm_event.wait()
        return self._confirm_yes

    def _model(self) -> ModelClient:
        if self._client is None:
            self._client = client_from_settings(self._settings)
        return self._client

    def _build_store(self) -> Store:
        base = self._scope.store()
        known = set(base.virtual_roots)
        extra = [
            Mount(item.virtual, Path(item.host))
            for item in self._settings.mounts
            if item.virtual not in known
        ]
        if not extra:
            return base
        return Store([*base.iter_mounts(), *extra], hidden_roots=base.hidden_roots)
