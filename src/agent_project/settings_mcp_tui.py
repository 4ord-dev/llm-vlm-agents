"""MCP server list inside Settings. Env servers stay locked."""

import json

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Input, Label, OptionList, Select, Static
from textual.widgets.option_list import Option
from textual.worker import Worker, WorkerState

from agent_project.consts import MCP_TRANSPORT_HTTP, MCP_TRANSPORT_STDIO
from agent_project.mcp_catalog import find_record, parse_args, records
from agent_project.mcp_client import (
    add_mcp_server,
    probe_mcp_server,
    remove_mcp_server,
    update_mcp_server,
)

_HELP = (
    "stdio launches a command on this machine. "
    "http calls one URL. "
    "Servers from MCP_SERVERS stay fixed."
)
_TEXT_FIELDS = ("#mcp-name", "#mcp-command", "#mcp-args", "#mcp-cwd", "#mcp-url")


class McpServersPane(Vertical):
    """Add, change, remove, and check MCP servers."""

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self._selected = ""

    def compose(self) -> ComposeResult:
        yield Static(id="mcp-form-error")
        with VerticalScroll(id="mcp-scroll"):
            yield Static(_HELP)
            yield OptionList(id="mcp-server-list")
            yield Label("Name")
            yield Input(id="mcp-name")
            yield Label("Transport")
            yield Select(
                [("stdio", MCP_TRANSPORT_STDIO), ("http", MCP_TRANSPORT_HTTP)],
                value=MCP_TRANSPORT_STDIO,
                allow_blank=False,
                id="mcp-transport",
            )
            yield Label("Command")
            yield Input(id="mcp-command", placeholder="python")
            yield Label("Arguments")
            yield Input(id="mcp-args", placeholder='["-m", "agent_project.mcp_ping"]')
            yield Label("Working directory")
            yield Input(id="mcp-cwd")
            yield Label("URL")
            yield Input(id="mcp-url", placeholder="http://127.0.0.1:8765/mcp")
            yield Static(id="mcp-check-result")
        with Horizontal(classes="settings-row"):
            yield Button("Add", id="mcp-add")
            yield Button("Update", id="mcp-update")
            yield Button("Remove", id="mcp-remove")
            yield Button("Check", id="mcp-check")

    def on_mount(self) -> None:
        self._fill()
        self._show_error("")
        self._show_result("")

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_list.id != "mcp-server-list":
            return
        event.stop()
        name = str(event.option.id or "")
        self._selected = name
        record = find_record(name)
        if record is None:
            return
        self.query_one("#mcp-name", Input).value = record.name
        self.query_one("#mcp-transport", Select).value = record.transport
        self.query_one("#mcp-command", Input).value = record.command
        self.query_one("#mcp-args", Input).value = _args_text(record.args)
        self.query_one("#mcp-cwd", Input).value = record.cwd or ""
        self.query_one("#mcp-url", Input).value = record.url
        for field_id in _TEXT_FIELDS:
            self.query_one(field_id, Input).disabled = record.locked
        self.query_one("#mcp-transport", Select).disabled = record.locked
        self.query_one("#mcp-update", Button).disabled = record.locked
        self.query_one("#mcp-remove", Button).disabled = record.locked

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id
        if button_id == "mcp-add":
            event.stop()
            self._add()
            return
        if button_id == "mcp-update":
            event.stop()
            self._update()
            return
        if button_id == "mcp-remove":
            event.stop()
            self._remove()
            return
        if button_id == "mcp-check":
            event.stop()
            self._check()

    def _add(self) -> None:
        args_json, error = self._typed_args()
        if error:
            self._show_error(error)
            return
        result = add_mcp_server(
            self.query_one("#mcp-name", Input).value,
            str(self.query_one("#mcp-transport", Select).value),
            self.query_one("#mcp-command", Input).value,
            args_json,
            self.query_one("#mcp-cwd", Input).value,
            self.query_one("#mcp-url", Input).value,
        )
        self._after_edit(result.text)

    def _update(self) -> None:
        if not self._selected:
            self._show_error("Select a server to update.")
            return
        args_json, error = self._typed_args()
        if error:
            self._show_error(error)
            return
        result = update_mcp_server(
            self._selected,
            new_name=self.query_one("#mcp-name", Input).value,
            transport=str(self.query_one("#mcp-transport", Select).value),
            command=self.query_one("#mcp-command", Input).value,
            args_json=args_json,
            cwd=self.query_one("#mcp-cwd", Input).value,
            url=self.query_one("#mcp-url", Input).value,
        )
        if _ok(result.text):
            self._selected = self.query_one("#mcp-name", Input).value.strip()
        self._after_edit(result.text)

    def _remove(self) -> None:
        name = self._selected or self.query_one("#mcp-name", Input).value
        result = remove_mcp_server(name)
        if _ok(result.text):
            self._selected = ""
            self._clear_inputs()
        self._after_edit(result.text)

    def _check(self) -> None:
        name = self._selected or self.query_one("#mcp-name", Input).value.strip()
        if not name:
            self._show_error("Select a server to check.")
            return
        self._show_error("")
        self.query_one("#mcp-check", Button).disabled = True
        self.run_worker(lambda: probe_mcp_server(name), thread=True, exclusive=True)

    def on_worker_state_changed(self, event: Worker.StateChanged) -> None:
        if event.state not in {
            WorkerState.SUCCESS,
            WorkerState.ERROR,
            WorkerState.CANCELLED,
        }:
            return
        self.query_one("#mcp-check", Button).disabled = False
        if event.state != WorkerState.SUCCESS:
            self._show_result("The check failed.")
            return
        report = event.worker.result
        if not isinstance(report, dict):
            self._show_result("The check failed.")
            return
        tools = report.get("tools") or []
        names = ""
        if isinstance(tools, list) and tools:
            names = ", ".join(str(item) for item in tools)
        message = str(report.get("message") or "")
        if names:
            message = f"{message} Tools: {names}."
        self._show_result(message)

    def _typed_args(self) -> tuple[str, str | None]:
        parsed, error = parse_args(self.query_one("#mcp-args", Input).value)
        if error or parsed is None:
            return "", error or "Arguments must be a JSON list of strings."
        return json.dumps(list(parsed)), None

    def _after_edit(self, text: str) -> None:
        message = _error_message(text)
        if message is None:
            self._show_error("")
            self._fill()
            return
        self._show_error(message)

    def _fill(self) -> None:
        listing = self.query_one("#mcp-server-list", OptionList)
        listing.clear_options()
        for item in records():
            mark = " locked" if item.locked else ""
            listing.add_option(
                Option(f"{item.name} · {item.transport}{mark}", id=item.name)
            )

    def _clear_inputs(self) -> None:
        for field_id in _TEXT_FIELDS:
            field = self.query_one(field_id, Input)
            field.value = ""
            field.disabled = False
        transport = self.query_one("#mcp-transport", Select)
        transport.value = MCP_TRANSPORT_STDIO
        transport.disabled = False
        self.query_one("#mcp-update", Button).disabled = False
        self.query_one("#mcp-remove", Button).disabled = False

    def _show_error(self, message: str) -> None:
        self.query_one("#mcp-form-error", Static).update(message)

    def _show_result(self, message: str) -> None:
        self.query_one("#mcp-check-result", Static).update(message)


def _args_text(args: tuple[str, ...]) -> str:
    if not args:
        return ""
    return json.dumps(list(args), ensure_ascii=False)


def _ok(text: str) -> bool:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return False
    return isinstance(payload, dict) and payload.get("status") == "ok"


def _error_message(text: str) -> str | None:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return text
    if not isinstance(payload, dict) or payload.get("status") == "ok":
        return None
    message = payload.get("message")
    return str(message) if message else text
