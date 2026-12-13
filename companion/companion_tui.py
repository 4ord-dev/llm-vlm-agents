# /// script
# requires-python = ">=3.11"
# dependencies = ["textual>=8.2.8", "pyserial>=3.5"]
# ///
"""Edit the companion config and pair desks from a terminal UI.

Run it beside agentic_companion.py: it loads that file and reuses its config,
service and pairing functions, so the server script needs no textual.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.timer import Timer
from textual.widgets import (
    Button,
    Checkbox,
    DataTable,
    Footer,
    Input,
    Label,
    RadioButton,
    RadioSet,
    SelectionList,
    Static,
    TabbedContent,
    TabPane,
)
from textual.widgets.selection_list import Selection

COMPANION_FILE = "agentic_companion.py"
DEFAULT_NAME = "Companion"
DEFAULT_STATE_DIR = "~/.agentic-companion"
BACKUP_SUFFIX = ".bak"
TEMP_SUFFIX = ".tmp"
REFRESH_S = 3
LOOPBACK = "127.0.0.1"
NO_FOLDERS = "No file access: the agent can use tools but sees no folders"
NO_CODE = "No pairing code is waiting"
HOME_MODE_ID = "mode-home"
CHOSEN_MODE_ID = "mode-chosen"
HOME_MODE_TEXT = "Home folder: the agent sees your whole home folder as /home."
CHOSEN_MODE_TEXT = "Chosen folders: the agent sees only the folders you add."
MOUNT_TIP = "A folder is shown to the agent under its own name (a mount)."
PAIR_STEPS = "In Agentic: Devices → Discover → enter this code"
READ_ONLY_TOOLS = ("list_dir", "read_file")
FILE_WRITE_TOOLS = ("write_file", "mkdir", "move", "copy", "delete")
PRESET_READ = "preset-read"
PRESET_FILES = "preset-files"
PRESET_ALL = "preset-all"
PAIR_TABLE = "pairs-table"
MOUNT_TABLE = "mount-table"
CODE_GROUP_SEPARATOR = " "
PORT_TABLE = "ports-table"
COMMAND_LIST = "command-list"
PRESET_CMD_ALL = "cmd-all"
PRESET_CMD_READ = "cmd-read"
TOOLS_YES = "tools-yes"
TOOLS_NO = "tools-no"
READ_COMMAND_PREFIX = "get_"
PORT_ACTIONS = ("toggle_port", "describe_port", "rescan_ports")
PORTS_TAB = "ports"
SAVED_PORTS_NOTE = "Allowed ports are saved with Save (Ctrl+S)."
IDENTITY_NOTE = (
    "VID:PID survives a changed COM number; a port name does not. A row with a "
    "VID:PID is allowed by VID:PID, any other row by its port name."
)
RUNNING_TEXT = (
    "Stop the companion, or describe from Agentic (`device_ports describe`)."
)
PORT_WARNINGS = (
    "Close the Arduino IDE Serial Monitor: it holds the port\n"
    "COM numbers can change; prefer VID:PID"
)
TOOLS_QUESTION = (
    "Also let the agent use list_ports, describe_port, port_call and port_man? "
    "Without them it cannot reach any port."
)


def load_companion() -> Any:
    """Load agentic_companion.py from this folder without importing a package."""
    path = Path(__file__).resolve().with_name(COMPANION_FILE)
    spec = importlib.util.spec_from_file_location("agentic_companion_ref", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


companion = load_companion()


@dataclass
class Draft:
    """The editable config. `as_config` has the shape dump_config expects."""

    name: str
    port: int | None
    virtual: bool
    deny: tuple[str, ...]
    mounts: list[dict[str, Any]]
    allow: list[str]
    local_tools: dict[str, dict[str, Any]]
    idle_close_s: int = companion.IDLE_CLOSE_S
    ports: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_config(cls, config: dict[str, Any]) -> Draft:
        return cls(
            name=config.get("name") or DEFAULT_NAME,
            port=config.get("port"),
            virtual=config["virtual"],
            deny=tuple(config["deny"]),
            mounts=[dict(mount) for mount in config["mounts"]],
            allow=list(config["allow"]),
            local_tools=copy.deepcopy(config["local_tools"]),
            idle_close_s=config.get("idle_close_s", companion.IDLE_CLOSE_S),
            ports=[dict(entry) for entry in config.get("ports", [])],
        )

    @classmethod
    def minimal(cls, name: str = DEFAULT_NAME) -> Draft:
        allow = ", ".join(f'"{tool}"' for tool in companion.DEFAULT_ALLOW)
        text = (
            f'[server]\nname = "{name}"\nport = {companion.DEFAULT_PORT}\n'
            f"[paths]\nvirtual = false\ndeny = []\n[tools]\nallow = [{allow}]\n"
        )
        return cls.from_config(companion.load_config(text))

    def as_config(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "port": self.port,
            "virtual": self.virtual,
            "deny": self.deny,
            "mounts": [dict(m) for m in self.mounts] if self.virtual else [],
            "allow": tuple(self.allow),
            "local_tools": self.local_tools,
            "idle_close_s": self.idle_close_s,
            "ports": [dict(entry) for entry in self.ports],
        }

    def has_writable_folder(self) -> bool:
        return any(not mount["read_only"] for mount in self.mounts)


def read_draft(config_path: Path) -> tuple[Draft, str | None]:
    """The saved config as a draft, plus a message when the file is unusable."""
    if not config_path.is_file():
        return Draft.minimal(), None
    try:
        text = config_path.read_text(encoding="utf-8")
        return Draft.from_config(companion.load_config(text)), None
    except (OSError, companion.ConfigError) as error:
        return Draft.minimal(), f"Could not use {config_path.name}: {error}"


def check_draft(draft: Draft) -> tuple[str, str | None, list[str]]:
    """Return the TOML text, a blocking error, and warnings for a draft."""
    text = companion.dump_config(draft.as_config())
    try:
        companion.load_config(text)
    except companion.ConfigError as error:
        return text, str(error), []
    return text, None, companion.config_issues(text)


def status_label(port: int) -> str:
    """Plain-English state from a port probe and the OS service state."""
    state = companion.service_state()
    if companion.probe_running(port, LOOPBACK) or state == companion.STATE_RUNNING:
        return "Running"
    if state == companion.STATE_INSTALLED:
        return "Service installed, not running"
    return "Not running"


def mount_problem(name: str, taken: list[str]) -> str:
    """Why a folder name cannot be used, or an empty string."""
    if name in companion.RESERVED_MOUNTS:
        return f"The name '{name}' is reserved. Pick another one."
    if companion.MOUNT_NAME.fullmatch(name) is None:
        return "Use 1 to 32 letters, digits, dash or underscore."
    if name in taken:
        return f"There is already a folder named '{name}'."
    return ""


class MountEditor(ModalScreen[dict[str, Any] | None]):
    """Add or edit one folder the agent may see."""

    def __init__(self, taken: list[str], mount: dict[str, Any] | None = None):
        super().__init__()
        self.taken = taken
        self.initial = mount or {"name": "", "real": "", "read_only": True}
        self.problem_text = ""

    def compose(self) -> ComposeResult:
        with Vertical(id="mount-dialog"):
            yield Label("Folder the agent may see")
            yield Input(self.initial["name"], placeholder="Name", id="mount-name")
            yield Input(self.initial["real"], placeholder="Folder", id="mount-real")
            yield Checkbox("Read-only", self.initial["read_only"], id="mount-ro")
            yield Static("", id="mount-problem", markup=False)
            with Horizontal():
                yield Button("OK", id="mount-ok", variant="primary")
                yield Button("Cancel", id="mount-cancel")

    def on_mount(self) -> None:
        self.validate()

    @on(Input.Changed)
    def validate(self) -> None:
        name = self.query_one("#mount-name", Input).value.strip()
        real = self.query_one("#mount-real", Input).value.strip()
        problem = mount_problem(name, self.taken)
        note = ""
        if not problem and real and not Path(real).expanduser().is_dir():
            note = "Warning: this folder does not exist yet."
        self.problem_text = problem or note
        self.query_one("#mount-problem", Static).update(self.problem_text)
        self.query_one("#mount-ok", Button).disabled = bool(problem) or not real

    @on(Button.Pressed)
    def pressed(self, event: Button.Pressed) -> None:
        if event.button.id != "mount-ok":
            self.dismiss(None)
            return
        real = self.query_one("#mount-real", Input).value.strip()
        self.dismiss(
            {
                "name": self.query_one("#mount-name", Input).value.strip(),
                "real": str(Path(real).expanduser()),
                "read_only": self.query_one("#mount-ro", Checkbox).value,
            }
        )


class ToolsQuestion(ModalScreen[bool]):
    """Ask once whether to add the serial tool names to the allowed tools."""

    BINDINGS = [Binding("ctrl+s", "save_with_tools", "Yes and save")]

    def action_save_with_tools(self) -> None:
        """Ctrl+S here means yes, then save, so the ports are never lost."""
        self.dismiss(True)
        self.app.call_later(self.app.run_action, "save")

    def compose(self) -> ComposeResult:
        with Vertical(id="tools-dialog"):
            yield Static(TOOLS_QUESTION, id="tools-question")
            with Horizontal():
                yield Button("Yes", id=TOOLS_YES, variant="primary")
                yield Button("No", id=TOOLS_NO)

    @on(Button.Pressed)
    def pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == TOOLS_YES)


class CompanionTui(App[None]):
    """Status, folders, tools and pairing for one companion."""

    CSS = """
    #top { height: 1; padding: 0 1; background: $boost; }
    #chip { dock: right; text-style: bold; }
    #bar { height: auto; padding: 0 1; border-top: solid $primary; }
    #code { text-style: bold; height: 3; content-align: center middle; }
    #mount-dialog { width: 70; height: auto; padding: 1 2; background: $surface;
        border: thick $primary; }
    MountEditor, ToolsQuestion { align: center middle; }
    #tools-dialog { width: 70; height: auto; padding: 1 2; background: $surface;
        border: thick $primary; }
    #ports-table { height: 8; }
    #port-warnings { dock: bottom; height: 2; padding: 0 1; color: $warning; }
    .warn { color: $warning; }
    .bad { color: $error; }
    """
    BINDINGS = [
        Binding("ctrl+s", "save", "Save"),
        Binding("ctrl+r", "revert", "Revert"),
        Binding("u", "unpair", "Unpair"),
        Binding("space", "toggle_port", "Allow port"),
        Binding("d", "describe_port", "Describe"),
        Binding("r", "rescan_ports", "Rescan"),
    ]

    def __init__(self, state_dir: Path, config_path: Path) -> None:
        super().__init__()
        self.state_dir = state_dir
        self.config_path = config_path
        self.draft, self.startup_error = read_draft(config_path)
        self.saved = copy.deepcopy(self.draft)
        self.timer: Timer | None = None
        self.pair_ids: list[str] = []
        self.ports: list[dict[str, str]] = []
        self.described: dict[str, str] | None = None
        self.hub: Any = None
        self.device: dict[str, Any] = {}
        self.port_status = ""
        self.tools_agreed = False

    @property
    def port(self) -> int:
        return self.draft.port or companion.DEFAULT_PORT

    def compose(self) -> ComposeResult:
        with Horizontal(id="top"):
            yield Static(self.draft.name, id="device")
            yield Static("", id="chip")
        with TabbedContent(initial="status"):
            with TabPane("Status", id="status"):
                yield from self.compose_status()
            with TabPane("Files", id="files"):
                yield from self.compose_files()
            with TabPane("Tools", id="tools"):
                yield from self.compose_tools()
            with TabPane("Pairing", id="pairing"):
                yield from self.compose_pairing()
            with TabPane("Ports", id=PORTS_TAB):
                yield from self.compose_ports()
        with Vertical(id="bar"):
            with Horizontal():
                yield Button("Save (Ctrl+S)", id="save", variant="primary")
                yield Button("Revert", id="revert")
                yield Static("", id="dirty")
            yield Static("", id="issues", markup=False)
        yield Footer()

    def compose_status(self) -> ComposeResult:
        with VerticalScroll():
            yield Input(self.draft.name, id="name")
            yield Static("", id="state")
            yield Static(f"Address: {companion.local_ip()}:{self.port}")
            yield Static(f"Config: {self.config_path}", markup=False)
            yield Label("Paired devices (press U to unpair the selected one)")
            yield DataTable(id=PAIR_TABLE, cursor_type="row")
            with Horizontal():
                yield Button("Install service", id="install")
                yield Button("Uninstall service", id="uninstall")
                yield Button("Restart service", id="restart")

    def compose_files(self) -> ComposeResult:
        with VerticalScroll():
            heading = Label("Folders the agent may see")
            heading.tooltip = MOUNT_TIP
            yield heading
            with RadioSet(id="mode"):
                yield RadioButton(
                    "Home folder", id=HOME_MODE_ID, value=not self.draft.virtual
                )
                yield RadioButton(
                    "Chosen folders", id=CHOSEN_MODE_ID, value=self.draft.virtual
                )
            yield Static(HOME_MODE_TEXT, id="mode-text")
            with Vertical(id="chosen"):
                yield DataTable(id=MOUNT_TABLE, cursor_type="row")
                yield Static(NO_FOLDERS, id="no-folders")
                with Horizontal():
                    yield Button("Add", id="add")
                    yield Button("Edit", id="edit")
                    yield Button("Remove", id="remove")

    def compose_tools(self) -> ComposeResult:
        with VerticalScroll():
            yield Label("Tools the agent may use")
            yield SelectionList[str](*self.tool_choices(), id="tool-list")
            with Horizontal():
                yield Button("Read only", id=PRESET_READ)
                yield Button("Files read and write", id=PRESET_FILES)
                yield Button("Everything", id=PRESET_ALL)
            yield Static("", id="tool-warning", classes="warn")
            yield Static("", id="local-note")

    def compose_ports(self) -> ComposeResult:
        yield Static(PORT_WARNINGS, id="port-warnings", markup=False)
        with VerticalScroll():
            yield Label("Serial ports (Space allow, D describe, R rescan)")
            yield DataTable(id=PORT_TABLE, cursor_type="row")
            yield Static(IDENTITY_NOTE, id="port-note", markup=False)
            yield Static("", id="port-status", markup=False)
            yield SelectionList[str](id=COMMAND_LIST)
            with Horizontal():
                yield Button("All commands", id=PRESET_CMD_ALL)
                yield Button("Read only (get_*)", id=PRESET_CMD_READ)

    def compose_pairing(self) -> ComposeResult:
        with VerticalScroll():
            yield Static("", id="code")
            yield Static("", id="paired")
            yield Button("New code", id="new-code", variant="primary")
            yield Static(PAIR_STEPS)

    def tool_choices(self) -> list[Selection[str]]:
        return [
            Selection(f"{name} ({kind})", name, name in self.draft.allow)
            for name, kind in companion.TOOL_CLASS.items()
        ]

    def on_mount(self) -> None:
        pairs = self.query_one(f"#{PAIR_TABLE}", DataTable)
        pairs.add_column("Paired device")
        mounts = self.query_one(f"#{MOUNT_TABLE}", DataTable)
        mounts.add_columns("Name", "Folder", "Read-only")
        self.query_one(f"#{PORT_TABLE}", DataTable).add_columns(
            "Port", "VID:PID", "Description", "Board", "Allowed"
        )
        self.query_one(f"#{COMMAND_LIST}").display = False
        self.scan_ports()
        self.refresh_all()
        self.timer = self.set_interval(REFRESH_S, self.refresh_status)

    def release_hub(self) -> None:
        """Close the serial handle so the next describe can open the port."""
        hub, self.hub = self.hub, None
        if hub is not None:
            hub.close()

    def on_unmount(self) -> None:
        self.release_hub()
        if self.timer is not None:
            self.timer.stop()

    def refresh_all(self) -> None:
        self.refresh_status()
        self.refresh_files()
        self.refresh_tools()
        self.refresh_pairing()
        self.refresh_ports()
        self.refresh_bar()

    def refresh_status(self) -> None:
        label = status_label(self.port)
        self.query_one("#chip", Static).update(label)
        self.query_one("#state", Static).update(f"State: {label}")
        absent = companion.service_state() == companion.STATE_ABSENT
        self.query_one("#restart", Button).disabled = absent
        pairs = [pair["id"] for pair in companion.read_pairs(self.state_dir)]
        if pairs == self.pair_ids:
            return
        self.pair_ids = pairs
        table = self.query_one(f"#{PAIR_TABLE}", DataTable)
        table.clear()
        for pair_id in pairs:
            table.add_row(pair_id, key=pair_id)
        self.refresh_pairing()

    def refresh_files(self) -> None:
        virtual = self.draft.virtual
        self.query_one("#chosen").display = virtual
        text = CHOSEN_MODE_TEXT if virtual else HOME_MODE_TEXT
        self.query_one("#mode-text", Static).update(text)
        table = self.query_one(f"#{MOUNT_TABLE}", DataTable)
        table.clear()
        for mount in self.draft.mounts:
            flag = "yes" if mount["read_only"] else "no"
            table.add_row(mount["name"], mount["real"], flag, key=mount["name"])
        self.query_one("#no-folders").display = not self.draft.mounts

    def refresh_tools(self) -> None:
        tools = self.query_one("#tool-list", SelectionList)
        tools.deselect_all()
        for name in self.draft.allow:
            if name in companion.TOOL_CLASS:
                tools.select(name)
        count = len(self.draft.local_tools)
        note = f"{count} local tool(s) in the file are kept as they are."
        self.query_one("#local-note", Static).update(note if count else "")
        self.refresh_tool_warning()

    def refresh_tool_warning(self) -> None:
        writes = [t for t in companion.WRITE_TOOLS if t in self.draft.allow]
        stuck = self.draft.virtual and not self.draft.has_writable_folder()
        text = ""
        if writes and stuck:
            text = "Write tools are on, but no folder can be changed."
        self.query_one("#tool-warning", Static).update(text)

    def scan_ports(self) -> None:
        try:
            self.ports = companion.detect_ports()
        except companion.PortError as error:
            self.ports = []
            self.set_port_status(str(error))

    def set_port_status(self, text: str) -> None:
        self.port_status = text
        self.query_one("#port-status", Static).update(text)

    def port_entry(self, info: dict[str, str]) -> dict[str, Any] | None:
        """The draft's own allow entry for a detected port, or None."""
        return companion.SerialHub.allowed({"ports": self.draft.ports}, info)

    def refresh_ports(self) -> None:
        table = self.query_one(f"#{PORT_TABLE}", DataTable)
        row = table.cursor_row
        table.clear()
        for index, info in enumerate(self.ports):
            allowed = "yes" if self.port_entry(info) else "no"
            table.add_row(
                info["port"],
                info["vid_pid"],
                info["description"],
                info["board_guess"],
                allowed,
                key=str(index),
            )
        if self.ports:
            table.move_cursor(row=min(row, len(self.ports) - 1))
        self.fill_commands()

    def fill_commands(self) -> None:
        """Show the described device's commands as a checklist for its entry."""
        commands = self.query_one(f"#{COMMAND_LIST}", SelectionList)
        entry = self.port_entry(self.described) if self.described else None
        commands.display = entry is not None and bool(self.device.get("commands"))
        commands.clear_options()
        if entry is None:
            return
        chosen = entry["commands"]
        for item in self.device.get("commands", []):
            name = item["name"]
            picked = chosen is None or name in chosen
            commands.add_option(
                Selection(f"{name}: {item.get('description', '')}", name, picked)
            )

    def selected_port(self) -> dict[str, str] | None:
        table = self.query_one(f"#{PORT_TABLE}", DataTable)
        if not self.ports:
            return None
        return self.ports[table.cursor_row]

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool:
        if action not in PORT_ACTIONS:
            return True
        return self.query_one(TabbedContent).active == PORTS_TAB

    def action_rescan_ports(self) -> None:
        self.scan_ports()
        self.refresh_ports()

    def action_toggle_port(self) -> None:
        info = self.selected_port()
        if info is None:
            return
        entry = self.port_entry(info)
        if entry is not None:
            self.draft.ports.remove(entry)
            self.refresh_ports()
            self.refresh_bar()
            return
        vid_pid = info["vid_pid"].lower()
        self.draft.ports.append(
            {
                "port": "" if vid_pid else info["port"],
                "vid_pid": vid_pid,
                "commands": None,
            }
        )
        self.refresh_ports()
        self.refresh_bar()
        self.ensure_serial_tools()

    def add_serial_tools(self) -> None:
        for name in companion.SERIAL_TOOLS:
            if name not in self.draft.allow:
                self.draft.allow.append(name)
        self.refresh_tools()
        self.refresh_bar()

    def ensure_serial_tools(self) -> None:
        missing = [t for t in companion.SERIAL_TOOLS if t not in self.draft.allow]
        if not missing:
            return
        if self.tools_agreed:
            self.add_serial_tools()
            return

        def answered(agreed: bool | None) -> None:
            if not agreed:
                return
            self.tools_agreed = True
            self.add_serial_tools()

        self.push_screen(ToolsQuestion(), answered)

    def cached_description(self, port: str) -> dict[str, Any]:
        try:
            text = (self.state_dir / companion.PORT_CACHE).read_text(encoding="utf-8")
            cached = json.loads(text).get(port)
        except (OSError, ValueError, AttributeError):
            return {}
        return cached if isinstance(cached, dict) else {}

    async def action_describe_port(self) -> None:
        info = self.selected_port()
        if info is None:
            return
        if self.port_entry(info) is None:
            self.set_port_status("Allow the port first (Space), then describe it.")
            return
        self.described = info
        if companion.probe_running(self.port, LOOPBACK):
            self.device = self.cached_description(info["port"])
            self.set_port_status(RUNNING_TEXT)
            self.fill_commands()
            return
        self.hub = companion.SerialHub(self.state_dir, self.draft.as_config())
        self.set_port_status(f"Asking {info['port']} what it can do...")
        try:
            self.device = await asyncio.to_thread(
                self.hub.describe, info["port"], True
            )
        except (companion.PortError, companion.PathDenied, OSError) as error:
            self.device = {}
            self.set_port_status(f"Could not describe {info['port']}: {error}")
            self.fill_commands()
            return
        finally:
            self.release_hub()
        name = self.device.get("name", "")
        self.set_port_status(f"{info['port']}: {name}. {SAVED_PORTS_NOTE}")
        self.fill_commands()

    @on(SelectionList.SelectedChanged, f"#{COMMAND_LIST}")
    def commands_changed(self, event: SelectionList.SelectedChanged) -> None:
        entry = self.port_entry(self.described) if self.described else None
        if entry is None:
            return
        names = [item["name"] for item in self.device.get("commands", [])]
        chosen = set(event.selection_list.selected)
        if not chosen.issubset(names):
            return
        picked = tuple(name for name in names if name in chosen)
        entry["commands"] = None if len(picked) == len(names) else picked
        self.refresh_bar()

    def apply_command_preset(self, read_only: bool) -> None:
        entry = self.port_entry(self.described) if self.described else None
        if entry is None:
            return
        names = [item["name"] for item in self.device.get("commands", [])]
        picked = [n for n in names if n.startswith(READ_COMMAND_PREFIX)]
        entry["commands"] = tuple(picked) if read_only else None
        self.fill_commands()
        self.refresh_bar()

    def refresh_pairing(self) -> None:
        try:
            code = companion.show_code(self.state_dir)
            shown = CODE_GROUP_SEPARATOR.join(code)
        except companion.ConfigError:
            shown = NO_CODE
        self.query_one("#code", Static).update(shown)
        paired = "A desk is paired." if self.pair_ids else "No desk is paired yet."
        self.query_one("#paired", Static).update(paired)

    def refresh_bar(self) -> None:
        _, error, warnings = check_draft(self.draft)
        dirty = self.draft != self.saved
        self.query_one("#dirty", Static).update("Unsaved changes" if dirty else "")
        self.query_one("#save", Button).disabled = error is not None
        lines = [f"Error: {error}"] if error else [f"Warning: {w}" for w in warnings]
        if self.startup_error:
            lines.insert(0, self.startup_error)
        self.query_one("#issues", Static).update("\n".join(lines))
        self.refresh_tool_warning()

    def changed(self) -> None:
        self.query_one("#device", Static).update(self.draft.name)
        self.refresh_bar()

    @on(Input.Changed, "#name")
    def name_changed(self, event: Input.Changed) -> None:
        self.draft.name = event.value.strip() or DEFAULT_NAME
        self.changed()

    @on(RadioSet.Changed, "#mode")
    def mode_changed(self, event: RadioSet.Changed) -> None:
        self.draft.virtual = event.pressed.id == CHOSEN_MODE_ID
        self.refresh_files()
        self.changed()

    @on(SelectionList.SelectedChanged, "#tool-list")
    def tools_changed(self, event: SelectionList.SelectedChanged) -> None:
        chosen = set(event.selection_list.selected)
        self.draft.allow = [n for n in companion.TOOL_CLASS if n in chosen]
        self.changed()

    def apply_preset(self, names: list[str]) -> None:
        self.draft.allow = [n for n in companion.TOOL_CLASS if n in names]
        self.refresh_tools()
        self.refresh_bar()

    def selected_mount(self) -> int | None:
        table = self.query_one(f"#{MOUNT_TABLE}", DataTable)
        if not self.draft.mounts:
            return None
        return table.cursor_row

    def edit_mount(self, index: int | None) -> None:
        mount = None if index is None else self.draft.mounts[index]
        taken = [m["name"] for i, m in enumerate(self.draft.mounts) if i != index]

        def done(result: dict[str, Any] | None) -> None:
            if result is None:
                return
            if index is None:
                self.draft.mounts.append(result)
            else:
                self.draft.mounts[index] = result
            self.refresh_files()
            self.refresh_bar()

        self.push_screen(MountEditor(taken, mount), done)

    def run_service(self, action: Any, *args: Any) -> None:
        try:
            action(*args)
        except (companion.ConfigError, OSError, subprocess.SubprocessError) as error:
            self.notify(str(error), severity="error")
            return
        self.refresh_status()

    @on(Button.Pressed)
    def pressed(self, event: Button.Pressed) -> None:
        button = event.button.id
        presets = {
            PRESET_READ: [*companion.DEFAULT_ALLOW, *READ_ONLY_TOOLS],
            PRESET_FILES: [
                *companion.DEFAULT_ALLOW,
                *READ_ONLY_TOOLS,
                *FILE_WRITE_TOOLS,
            ],
            PRESET_ALL: list(companion.TOOL_CLASS),
        }
        if button in presets:
            self.apply_preset(presets[button])
        elif button == "save":
            self.action_save()
        elif button == "revert":
            self.action_revert()
        elif button == "add":
            self.edit_mount(None)
        elif button == "edit":
            self.edit_mount(self.selected_mount())
        elif button == "remove":
            self.remove_mount()
        elif button == "install":
            self.run_service(
                companion.install_service, self.state_dir, self.config_path
            )
        elif button == "uninstall":
            self.run_service(companion.uninstall_service)
        elif button == "restart":
            self.run_service(companion.restart_service)
        elif button == "new-code":
            self.new_code()
        elif button == PRESET_CMD_ALL:
            self.apply_command_preset(False)
        elif button == PRESET_CMD_READ:
            self.apply_command_preset(True)

    def remove_mount(self) -> None:
        index = self.selected_mount()
        if index is None:
            return
        del self.draft.mounts[index]
        self.refresh_files()
        self.refresh_bar()

    def new_code(self) -> None:
        try:
            companion.new_code_file(self.state_dir)
        except OSError as error:
            self.notify(str(error), severity="error")
            return
        self.refresh_pairing()

    def action_unpair(self) -> None:
        table = self.query_one(f"#{PAIR_TABLE}", DataTable)
        if not table.row_count:
            return
        row = table.coordinate_to_cell_key(table.cursor_coordinate).row_key
        companion.forget_pair(self.state_dir, str(row.value))
        self.pair_ids = []
        self.refresh_status()

    def action_revert(self) -> None:
        self.draft = copy.deepcopy(self.saved)
        self.query_one("#name", Input).value = self.draft.name
        self.query_one(f"#{HOME_MODE_ID}", RadioButton).value = not self.draft.virtual
        self.query_one(f"#{CHOSEN_MODE_ID}", RadioButton).value = self.draft.virtual
        self.refresh_all()

    def action_save(self) -> None:
        text, error, _ = check_draft(self.draft)
        if error:
            self.notify(error, severity="error")
            return
        path = self.config_path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.is_file():
                shutil.copy2(path, path.with_name(path.name + BACKUP_SUFFIX))
            temp = path.with_name(path.name + TEMP_SUFFIX)
            temp.write_text(text, encoding="utf-8")
            os.replace(temp, path)
        except OSError as failure:
            self.notify(str(failure), severity="error")
            return
        self.saved = copy.deepcopy(self.draft)
        self.startup_error = None
        self.refresh_bar()
        self.notify("Saved. Restart the service to apply it.")


def check_report(state_dir: Path, config_path: Path) -> str:
    """The text printed by --check: status, address and config issues."""
    draft, startup_error = read_draft(config_path)
    port = draft.port or companion.DEFAULT_PORT
    allowed = ", ".join(e["vid_pid"] or e["port"] for e in draft.ports)
    lines = [
        f"Device: {draft.name}",
        f"Status: {status_label(port)}",
        f"Address: {companion.local_ip()}:{port}",
        f"Config: {config_path}",
        f"Paired devices: {len(companion.read_pairs(state_dir))}",
        f"Allowed ports: {allowed or 'none'}",
    ]
    _, error, warnings = check_draft(draft)
    problems = [startup_error, error, *warnings]
    lines.extend(f"Issue: {p}" for p in problems if p)
    if not any(problems):
        lines.append("Config: no issues")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Companion settings")
    parser.add_argument("--state-dir", default=DEFAULT_STATE_DIR)
    parser.add_argument("--config", default=None)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    state_dir = Path(args.state_dir).expanduser()
    config_path = Path(args.config or state_dir / companion.CONFIG_NAME).expanduser()
    if args.check:
        print(check_report(state_dir, config_path))
        return 0
    CompanionTui(state_dir, config_path).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
