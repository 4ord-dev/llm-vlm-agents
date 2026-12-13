# /// script
# requires-python = ">=3.11"
# dependencies = ["zeroconf>=0.132", "websockets>=13", "pyserial>=3.5"]
# ///
"""Agentic companion: lets a desk agent on the same network send this machine a
notification or a message, after the owner paired them with a six-digit code.

Settings, folders and the pairing code are edited in companion_tui.py, which
sits in this same folder. Copy both files together.
  uv run companion_tui.py
  (Windows PowerShell: uv run .\\companion_tui.py)

Run the companion itself:
  uv run companion/agentic_companion.py --name "Nikita's phone-sim" --simulate
  (Windows PowerShell: uv run .\\agentic_companion.py --name "..." --simulate)

Only whitelisted commands are accepted (ping, info, notify, show_text, and, when
you opt in, clipboard_get / clipboard_set and the skills you list in skills.toml).
There is no way to run arbitrary shell from the desk.

The pairing and signing code below mirrors agent_project/devices/protocol.py on
purpose: this file must run alone. pyserial is imported only when a serial
command runs, so the file still imports without it.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import hmac
import ipaddress
import json
import os
import platform
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import threading
import time
import tomllib
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

VERSION = "2"
COMPANION_VERSION = "3"
UPDATE_COMMAND = "update_companion"
UPDATE_STAGING = "update-staging"
UPDATE_BACKUP = "update-backup"
UPDATE_KEEP = ("companion.toml", "pairs.json", "ports-cache.json")
UPDATE_FILES = ("agentic_companion.py", "companion_tui.py")
SERVICE_TYPE = "_agentic._tcp.local."
DEFAULT_PORT = 7788
CODE_DIGITS = 6
KEY_BYTES = 32
NONCE_BYTES = 16
REPLAY_WINDOW_S = 60.0
MAX_ATTEMPTS = 5
MAX_FRAME = 65_536
TITLE_MAX = 120
TEXT_MAX = 500
SKILL_TIMEOUT_S = 10
NOTIFY_TITLE_ENV = "AGENTIC_TITLE"
NOTIFY_TEXT_ENV = "AGENTIC_TEXT"
BALLOON_TIP_MS = 6000
BALLOON_SLEEP_S = 6
WINDOWS_CREATE_NO_WINDOW = 0x08000000
WINDOWS_BALLOON = (
    "Add-Type -AssemblyName System.Windows.Forms; "
    "Add-Type -AssemblyName System.Drawing; "
    "$icon = New-Object System.Windows.Forms.NotifyIcon; "
    "$icon.Icon = [System.Drawing.SystemIcons]::Information; "
    "$icon.Visible = $true; "
    f"$icon.ShowBalloonTip({BALLOON_TIP_MS}, "
    f"$env:{NOTIFY_TITLE_ENV}, $env:{NOTIFY_TEXT_ENV}, "
    "[System.Windows.Forms.ToolTipIcon]::Info); "
    f"Start-Sleep -Seconds {BALLOON_SLEEP_S}; "
    "$icon.Dispose()"
)
OUTPUT_MAX = 2000
HKDF_INFO = b"agentic-pair-v1"
PROOF_CLIENT = b"pair-client"
PROOF_SERVER = b"pair-server"
SIGNED_FIELDS = ("id", "ts", "nonce", "type", "body")
BASE_CAPS = ("ping", "info", "notify", "show_text")
CLIPBOARD_CAPS = ("clipboard_get", "clipboard_set")
SKILL_CAPS = ("list_skills", "run_skill")
NAME_PATTERN = re.compile(r"^[\w .'-]{1,60}$")
WINDOWS = "Windows"
DARWIN = "Darwin"
SKILLS_FILE = "skills.toml"
SKILLS_FILE_WINDOWS = "skills-windows.toml"
POWERSHELL = ["powershell", "-NoProfile", "-Command"]
CONFIG_NAME = "companion.toml"
PLIST_LABEL = "com.agentic.companion"
UNIT_NAME = "agentic-companion"
TASK_NAME = "AgenticCompanion"
WINDOWS_ADMIN_HINT = (
    "Windows refused to create the startup task. Close this window, open "
    "PowerShell as Administrator (right-click, Run as administrator), and run "
    "install-service again."
)
PENDING_CODE = "pending-code"
INSTALLED_SCRIPT = "agentic_companion.py"
TUI_SCRIPT = "companion_tui.py"
PAIR_ID_CHARS = 8
PROBE_TIMEOUT_S = 0.3
STATE_RUNNING = "running"
STATE_INSTALLED = "installed"
STATE_ABSENT = "absent"
WRITE_TOOLS = ("write_file", "mkdir", "move", "copy", "delete")
DUMP_HEADER = "# companion.toml. The companion reads this file when it starts.\n"
LOG_NAME = "companion.log"
HOME_PREFIX = "/home"
RESERVED_MOUNTS = ("home", "device", "port", "bluetooth")
BUILTIN_DENY = (".ssh", ".gnupg", ".aws", ".env", "Library/Keychains")
DEFAULT_ALLOW = ("ping", "info", "list_tools", "list_paths")
LIST_DIR_MAX = 200
READ_FILE_MAX = 256 * 1024
IMAGE_MAX_MIB = 25
_BYTES_PER_MIB = 1024 * 1024
IMAGE_READ_MAX = IMAGE_MAX_MIB * _BYTES_PER_MIB
ENCODING_BASE64 = "base64"
WRITE_FILE_MAX = 32 * 1024
MOUNT_NAME = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
PARAM_NAME = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
REMOVED_PATHS = (
    "paths.mode and [paths.virtual] were removed; "
    "use [paths] virtual = true and [[paths.mount]]."
)
TOOL_CLASS = {
    "ping": "read",
    "info": "read",
    "list_tools": "read",
    "list_paths": "read",
    "list_dir": "read",
    "read_file": "read",
    "write_file": "act",
    "mkdir": "act",
    "move": "act",
    "copy": "act",
    "delete": "act",
    "list_skills": "read",
    "notify": "notify",
    "show_text": "notify",
    "clipboard_get": "act",
    "clipboard_set": "act",
    "run_skill": "act",
    "call_tool": "act",
    "list_ports": "read",
    "describe_port": "read",
    "port_call": "act",
    "port_man": "read",
}
PORT_READ_PREFIX = "get_"
_TOP_KEYS = {"server", "paths", "tools", "local_tool", "ports"}
_SERVER_KEYS = {"name", "port"}
_PATH_KEYS = {"virtual", "deny", "mount"}
_MOUNT_KEYS = {"name", "real", "read_only"}
_TOOL_KEYS = {"allow"}
_LOCAL_KEYS = {"description", "argv", "params"}
_PORT_KEYS = {"idle_close_s", "allow"}
_PORT_ENTRY_KEYS = {"port", "vid_pid", "commands"}
PORT_CALL = "port_call"
PORT_MAN = "port_man"
SERIAL_TOOLS = ("list_ports", "describe_port", "port_call", "port_man")
DOC_MAX = 80
MAN_MAX = 400
NO_MANUAL = "no manual"
IDLE_CLOSE_S = 60
PORT_RESET_S = 2.0
SERIAL_TIMEOUT_S = 0.1
WRITE_TIMEOUT_S = 1
PORT_REPLY_S = 3
PORT_POLL_S = 0.05
BAUD = 115200
PORT_TEXT_MAX = 8 * 1024
PORT_LINE_MAX = 120
PATTERN_MAX = 200
VALUE_MAX = 64
LINE_FEED = 10
CTRL_LIMIT = 32
DELETE_ORD = 127
PORT_CACHE = "ports-cache.json"
VID_PID = re.compile(r"^[0-9a-f]{4}:[0-9a-f]{4}$")
VID_ARDUINO = 0x2341
VID_ARDUINO_OTHER = 0x2A03
VID_CH340 = 0x1A86
VID_CP210X = 0x10C4
VID_FTDI = 0x0403
BOARD_ARDUINO = "Arduino"
BOARD_CH340 = "CH340 (Arduino clone)"
BOARD_CP210X = "CP210x"
BOARD_FTDI = "FTDI"
_BOARDS = {
    VID_ARDUINO: BOARD_ARDUINO,
    VID_ARDUINO_OTHER: BOARD_ARDUINO,
    VID_CH340: BOARD_CH340,
    VID_CP210X: BOARD_CP210X,
    VID_FTDI: BOARD_FTDI,
}
QUERY = b"?\n"
CONFIG_EXAMPLE = """\
# Example companion.toml. Unknown keys refuse to start.
[server]
name = "Nikita's PC"
port = 7788
[paths]
virtual = false
# false: one path /home = your home folder. true: only [[paths.mount]]
deny = [".ssh", ".gnupg", ".aws", ".env", "Library/Keychains"]
# [[paths.mount]] only with virtual = true
# name cannot be home, device, port or bluetooth
# name = "test"
# real = "~/agentic-test"
# read_only = true         # optional
[tools]
allow = ["ping", "info", "list_tools", "list_paths", "list_dir", "read_file"]
# Serial tools, together: "list_ports", "describe_port", "port_call", "port_man"
# [ports]
# idle_close_s = 60
# [[ports.allow]]
# port = "COM3"          # exactly one of port or vid_pid
# vid_pid = "2341:0043"  # survives a changed COM number
# commands = ["get_time", "show"]
"""


def default_skills_path() -> Path:
    """The skills list that fits this OS, next to this file."""
    name = SKILLS_FILE_WINDOWS if platform.system() == WINDOWS else SKILLS_FILE
    return Path(__file__).with_name(name)


def clipboard_argv(write: bool) -> list[str]:
    """The command that reads or writes the clipboard on this OS."""
    system = platform.system()
    if system == DARWIN:
        return ["pbcopy"] if write else ["pbpaste"]
    if system == WINDOWS:
        return [*POWERSHELL, "$input | Set-Clipboard" if write else "Get-Clipboard"]
    return ["xclip", "-i"] if write else ["xclip", "-o"]


_SERIAL_READS = frozenset({"list_ports", "describe_port", PORT_MAN})


def _serial_is_read(command: str, args: dict[str, Any]) -> bool:
    """List, describe, man, and a get_ call do not ask the person at the device."""
    if command in _SERIAL_READS:
        return True
    if command != PORT_CALL:
        return False
    return str(args.get("command", "")).startswith(PORT_READ_PREFIX)


class ProtocolError(Exception):
    """A message that must be dropped."""


class ConfigError(Exception):
    """companion.toml cannot be used. The message says which key or value."""


class PathDenied(Exception):
    """A virtual path is outside its mount, denied, or not available."""


class ParamRejected(Exception):
    """A local-tool argument failed its regex."""


def _unexpected(keys: Any, allowed: set[str], where: str) -> None:
    if not isinstance(keys, dict):
        raise ConfigError(f"{where} must be a table.")
    extra = set(keys) - allowed
    if extra:
        raise ConfigError(f"Unknown config key {sorted(extra)[0]} in {where}.")


def load_config(text: str) -> dict[str, Any]:
    """Parse companion.toml. Unknown keys refuse to start."""
    try:
        loaded = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"Could not read the config: {error}") from error
    if not isinstance(loaded, dict):
        raise ConfigError("The config must be a table.")
    _unexpected(loaded, _TOP_KEYS, "the config")
    server = loaded.get("server", {})
    _unexpected(server, _SERVER_KEYS, "[server]")
    paths = loaded.get("paths", {})
    if "mode" in paths or isinstance(paths.get("virtual"), dict):
        raise ConfigError(REMOVED_PATHS)
    _unexpected(paths, _PATH_KEYS, "[paths]")
    virtual = paths.get("virtual", False)
    if not isinstance(virtual, bool):
        raise ConfigError("[paths].virtual must be true or false.")
    deny = paths.get("deny", [])
    if not isinstance(deny, list) or not all(isinstance(item, str) for item in deny):
        raise ConfigError("[paths].deny must be a list of strings.")
    mounts = []
    raw_mounts = paths.get("mount", [])
    if not isinstance(raw_mounts, list):
        raise ConfigError("[[paths.mount]] must be a list of tables.")
    if raw_mounts and not virtual:
        raise ConfigError("Mounts need [paths] virtual = true.")
    for item in raw_mounts:
        _unexpected(item, _MOUNT_KEYS, "[[paths.mount]]")
        name = str(item.get("name", ""))
        if name == "home":
            raise ConfigError(
                "Mount name 'home' is reserved; "
                "/home exists only when virtual paths are off."
            )
        if name in RESERVED_MOUNTS or MOUNT_NAME.fullmatch(name) is None:
            raise ConfigError(f"Mount name {name!r} is reserved or not allowed.")
        real = str(item.get("real", ""))
        if not real:
            raise ConfigError(f"Mount {name} needs a real path.")
        read_only = item.get("read_only", False)
        if not isinstance(read_only, bool):
            raise ConfigError(f"Mount {name} read_only must be true or false.")
        mounts.append(
            {
                "name": name,
                "real": str(Path(real).expanduser()),
                "read_only": read_only,
            }
        )
    tools = loaded.get("tools", {})
    _unexpected(tools, _TOOL_KEYS, "[tools]")
    allow = tools.get("allow", list(DEFAULT_ALLOW))
    if not isinstance(allow, list) or not all(isinstance(item, str) for item in allow):
        raise ConfigError("[tools].allow must be a list of strings.")
    local: dict[str, dict[str, Any]] = {}
    raw_local = loaded.get("local_tool", {})
    _unexpected(raw_local, set(raw_local), "[local_tool]")
    for name, item in raw_local.items():
        _unexpected(item, _LOCAL_KEYS, f"[local_tool.{name}]")
        argv = item.get("argv")
        params = item.get("params", {})
        parts_ok = isinstance(argv, list) and all(
            isinstance(part, str) for part in argv
        )
        if not parts_ok:
            raise ConfigError(f"[local_tool.{name}].argv must be a list of strings.")
        if not isinstance(params, dict) or not all(
            isinstance(value, str) for value in params.values()
        ):
            raise ConfigError(f"[local_tool.{name}].params must be a table of regexes.")
        local[str(name)] = {
            "description": str(item.get("description", "")),
            "argv": [str(part) for part in argv],
            "params": {str(key): str(value) for key, value in params.items()},
        }
    port = server.get("port")
    if port is not None and not isinstance(port, int):
        raise ConfigError("[server].port must be an integer.")
    idle_close_s, ports = _load_ports(loaded.get("ports", {}))
    return {
        "name": server.get("name"),
        "port": port,
        "virtual": virtual,
        "deny": tuple(dict.fromkeys([*BUILTIN_DENY, *deny])),
        "mounts": mounts,
        "allow": tuple(allow),
        "local_tools": local,
        "idle_close_s": idle_close_s,
        "ports": ports,
    }


def _load_ports(raw: Any) -> tuple[int, list[dict[str, Any]]]:
    """`[ports]` and `[[ports.allow]]`. Exactly one of port or vid_pid."""
    _unexpected(raw, _PORT_KEYS, "[ports]")
    idle = raw.get("idle_close_s", IDLE_CLOSE_S)
    if isinstance(idle, bool) or not isinstance(idle, int) or idle < 0:
        raise ConfigError("[ports].idle_close_s must be a non-negative integer.")
    entries = raw.get("allow", [])
    if not isinstance(entries, list):
        raise ConfigError("[[ports.allow]] must be a list of tables.")
    ports: list[dict[str, Any]] = []
    for item in entries:
        ports.append(_load_port_entry(item))
    return idle, ports


def _load_port_entry(item: Any) -> dict[str, Any]:
    _unexpected(item, _PORT_ENTRY_KEYS, "[[ports.allow]]")
    port = item.get("port")
    vid = item.get("vid_pid")
    has_port = isinstance(port, str) and bool(port)
    has_vid = isinstance(vid, str) and bool(vid)
    if "port" in item and not has_port:
        raise ConfigError("[[ports.allow]].port must be a non-empty string.")
    if "vid_pid" in item and not has_vid:
        raise ConfigError("[[ports.allow]].vid_pid must be a non-empty string.")
    if has_port == has_vid:
        raise ConfigError("[[ports.allow]] needs exactly one of port or vid_pid.")
    vid_text = ""
    if has_vid:
        vid_text = str(vid).lower()
        if VID_PID.fullmatch(vid_text) is None:
            raise ConfigError("[[ports.allow]].vid_pid must look like 2341:0043.")
    commands = None
    if "commands" in item:
        raw_commands = item["commands"]
        names_ok = isinstance(raw_commands, list) and all(
            isinstance(name, str) and name for name in raw_commands
        )
        if not names_ok:
            raise ConfigError("[[ports.allow]].commands must be a list of strings.")
        commands = tuple(raw_commands)
    return {
        "port": str(port) if has_port else "",
        "vid_pid": vid_text,
        "commands": commands,
    }


def _toml_str(value: str) -> str:
    """A TOML string. Windows paths stay literal so backslashes are not escapes."""
    if "\n" not in value and "'" not in value:
        return "'" + value + "'"
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return '"' + escaped + '"'


def _toml_list(values: list[str]) -> str:
    return "[" + ", ".join(_toml_str(item) for item in values) + "]"


def dump_config(config: dict[str, Any]) -> str:
    """TOML that load_config accepts and turns back into the same dict."""
    lines = [DUMP_HEADER, "[server]"]
    if config.get("name") is not None:
        lines.append(f"name = {_toml_str(str(config['name']))}")
    if config.get("port") is not None:
        lines.append(f"port = {int(config['port'])}")
    lines.append("[paths]")
    lines.append(f"virtual = {'true' if config['virtual'] else 'false'}")
    extra_deny = [item for item in config["deny"] if item not in BUILTIN_DENY]
    lines.append(f"deny = {_toml_list(list(extra_deny))}")
    for mount in config["mounts"]:
        lines.append("[[paths.mount]]")
        lines.append(f"name = {_toml_str(mount['name'])}")
        lines.append(f"real = {_toml_str(mount['real'])}")
        flag = "true" if mount["read_only"] else "false"
        lines.append(f"read_only = {flag}")
    lines.append("[tools]")
    lines.append(f"allow = {_toml_list(list(config['allow']))}")
    for name, tool in config["local_tools"].items():
        lines.append(f"[local_tool.{name}]")
        lines.append(f"description = {_toml_str(tool['description'])}")
        lines.append(f"argv = {_toml_list(list(tool['argv']))}")
        params = ", ".join(
            f"{key} = {_toml_str(pattern)}" for key, pattern in tool["params"].items()
        )
        lines.append("params = { " + params + " }")
    lines.append("[ports]")
    idle = int(config.get("idle_close_s", IDLE_CLOSE_S))
    lines.append(f"idle_close_s = {idle}")
    for entry in config.get("ports", []):
        lines.extend(_dump_port(entry))
    return "\n".join(lines) + "\n"


def _dump_port(entry: dict[str, Any]) -> list[str]:
    lines = ["[[ports.allow]]"]
    if entry.get("vid_pid"):
        lines.append(f"vid_pid = {_toml_str(str(entry['vid_pid']))}")
    else:
        lines.append(f"port = {_toml_str(str(entry.get('port', '')))}")
    commands = entry.get("commands")
    if commands is not None:
        lines.append(f"commands = {_toml_list(list(commands))}")
    return lines


def config_issues(config_text: str) -> list[str]:
    """Errors that block a save, then warnings the owner can still accept."""
    try:
        config = load_config(config_text)
    except ConfigError as error:
        return [str(error)]
    issues: list[str] = []
    for mount in config["mounts"]:
        if not Path(mount["real"]).is_dir():
            issues.append(f"Folder {mount['real']} is missing.")
    writes = [name for name in WRITE_TOOLS if name in config["allow"]]
    writable = [mount for mount in config["mounts"] if not mount["read_only"]]
    no_folder = config["virtual"] and not writable
    if writes and no_folder:
        issues.append(
            "Write tools are on, but there is no folder the agent can change."
        )
    if PORT_CALL not in config["allow"]:
        for entry in config["ports"]:
            label = entry["vid_pid"] or entry["port"]
            issues.append(
                f"Port {label} is allowed, but port_call is not in [tools].allow."
            )
    return issues


def path_mode_of(config: dict[str, Any]) -> str:
    """`home` by default, `virtual` with mounts, `none` when virtual and empty."""
    if not config.get("virtual"):
        return "home"
    if config.get("mounts"):
        return "virtual"
    return "none"


def tools_from_skills(skills: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Legacy skills stay callable as local tools named `skill:<name>`."""
    return {
        f"skill:{name}": {
            "description": f"Skill {name}.",
            "argv": [str(part) for part in item["argv"]],
            "params": {},
        }
        for name, item in skills.items()
    }


def bind_argv(
    argv: list[str], params: dict[str, str], values: dict[str, Any]
) -> list[str]:
    """Replace `{param}` in argv. Each value must match its regex. No shell."""

    def one(part: str) -> str:
        def replace(match: re.Match[str]) -> str:
            name = match.group(1)
            pattern = params.get(name)
            value = str(values.get(name, ""))
            if pattern is None or re.fullmatch(pattern, value) is None:
                raise ParamRejected(name)
            return value

        return PARAM_NAME.sub(replace, part)

    return [one(part) for part in argv]


def _fold(text: str) -> str:
    if sys.platform in {"darwin", "win32"}:
        return text.casefold()
    return text


def _denied(parts: list[str], deny: tuple[str, ...]) -> bool:
    folded = [_fold(part) for part in parts]
    for entry in deny:
        needle = [_fold(part) for part in entry.replace("\\", "/").split("/") if part]
        if not needle:
            continue
        width = len(needle)
        for start in range(len(folded) - width + 1):
            if folded[start : start + width] == needle:
                return True
    return False


def _inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


class PathSpace:
    """The virtual tree the companion is willing to read."""

    def __init__(self, config: dict[str, Any], home: Path | None = None) -> None:
        self.config = config
        self.home = (home or Path.home()).resolve()

    def roots(self) -> list[tuple[str, Path, bool]]:
        """`(virtual prefix, real directory, read_only)`."""
        if not self.config.get("virtual"):
            return [(HOME_PREFIX, self.home, False)]
        return [
            (
                f"/{mount['name']}",
                Path(mount["real"]).resolve(),
                bool(mount["read_only"]),
            )
            for mount in self.config["mounts"]
        ]

    def list_paths(self) -> list[dict[str, Any]]:
        return [
            {"path": prefix, "kind": "dir", "read_only": read_only}
            for prefix, _root, read_only in self.roots()
        ]

    def resolve(self, virtual: str) -> Path:
        """A real path inside one mount, or PathDenied."""
        if path_mode_of(self.config) == "none":
            raise PathDenied("No paths are available.")
        parts = self._parts(virtual)
        _prefix, root, _read_only = self._mount(parts)
        self._check_deny(parts)
        target = root.joinpath(*parts[1:])
        real = target.resolve()
        if not _inside(real, root):
            raise PathDenied("That path leaves its mount.")
        relative = real.relative_to(root)
        self._check_deny([parts[0], *relative.parts])
        return real

    def list_dir(self, virtual: str) -> list[str]:
        path = self.resolve(virtual)
        if not path.is_dir():
            raise PathDenied("That path is not a directory.")
        names = sorted(child.name for child in path.iterdir())
        return names[:LIST_DIR_MAX]

    def read_file(self, virtual: str, offset: int = 0, limit: int | None = None) -> str:
        path = self.resolve(virtual)
        if not path.is_file():
            raise PathDenied("That path is not a file.")
        start = max(int(offset), 0)
        cap = READ_FILE_MAX if limit is None else min(max(int(limit), 0), READ_FILE_MAX)
        with path.open("rb") as handle:
            handle.seek(start)
            chunk = handle.read(cap)
        if b"\x00" in chunk:
            raise PathDenied("That file is not text.")
        return chunk.decode("utf-8", errors="replace")

    def read_bytes(
        self, virtual: str, offset: int = 0, limit: int | None = None
    ) -> bytes:
        """Raw bytes, including images. A file over the image cap is refused."""
        path = self.resolve(virtual)
        if not path.is_file():
            raise PathDenied("That path is not a file.")
        start = max(int(offset), 0)
        if limit is None:
            cap = IMAGE_READ_MAX
        else:
            cap = min(max(int(limit), 0), IMAGE_READ_MAX)
        size = path.stat().st_size
        if size - start > cap:
            raise PathDenied("Too large.")
        with path.open("rb") as handle:
            handle.seek(start)
            return handle.read(cap)

    def resolve_new(self, virtual: str) -> Path:
        """A path whose parent exists inside the mount. The last name may be new."""
        if path_mode_of(self.config) == "none":
            raise PathDenied("No paths are available.")
        parts = self._parts(virtual)
        _prefix, root, _read_only = self._mount(parts)
        self._check_deny(parts)
        if len(parts) == 1:
            return root
        parent = root.joinpath(*parts[1:-1])
        if not parent.exists():
            raise PathDenied("The parent folder does not exist.")
        real_parent = parent.resolve()
        if not _inside(real_parent, root):
            raise PathDenied("That path leaves its mount.")
        self._check_deny([parts[0], *real_parent.relative_to(root).parts, parts[-1]])
        target = real_parent / parts[-1]
        if target.exists() or target.is_symlink():
            real = target.resolve()
            if not _inside(real, root):
                raise PathDenied("That path leaves its mount.")
            return real
        return target

    def require_writable(self, virtual: str) -> None:
        parts = self._parts(virtual)
        _prefix, _root, read_only = self._mount(parts)
        if read_only:
            raise PathDenied("That path is read-only.")

    def is_root(self, virtual: str) -> bool:
        return len(self._parts(virtual)) == 1

    def _parts(self, virtual: str) -> list[str]:
        text = virtual.replace("\\", "/")
        if not text.startswith("/"):
            raise PathDenied("Paths start with /.")
        parts = [part for part in text.split("/") if part not in ("", ".")]
        if any(part == ".." for part in parts):
            raise PathDenied("Paths cannot contain ..")
        if not parts:
            raise PathDenied("Name a path.")
        return parts

    def _mount(self, parts: list[str]) -> tuple[str, Path, bool]:
        prefix = "/" + parts[0]
        for name, root, read_only in self.roots():
            if name == prefix:
                return prefix, root, read_only
        raise PathDenied("That path is not mounted.")

    def _check_deny(self, parts: list[str]) -> None:
        if _denied(parts, self.config["deny"]):
            raise PathDenied("That path is denied.")


def peer_allowed(host: str) -> bool:
    """True for private, link-local and loopback addresses only."""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return bool(ip.is_private or ip.is_link_local or ip.is_loopback)


def derive_key(code: str, server_nonce: str, client_nonce: str) -> bytes:
    salt = bytes.fromhex(server_nonce) + bytes.fromhex(client_nonce)
    prk = hmac.new(salt, code.encode("utf-8"), hashlib.sha256).digest()
    return hmac.new(prk, HKDF_INFO + b"\x01", hashlib.sha256).digest()[:KEY_BYTES]


def pair_proof(key: bytes, role: bytes, server_nonce: str, client_nonce: str) -> str:
    material = role + bytes.fromhex(server_nonce) + bytes.fromhex(client_nonce)
    return hmac.new(key, material, hashlib.sha256).hexdigest()


def sign(key: bytes, message: dict[str, Any]) -> str:
    signed = {name: message.get(name) for name in SIGNED_FIELDS}
    raw = json.dumps(signed, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hmac.new(key, raw, hashlib.sha256).hexdigest()


def make_message(key: bytes, kind: str, body: dict[str, Any]) -> dict[str, Any]:
    message: dict[str, Any] = {
        "id": uuid.uuid4().hex,
        "ts": time.time(),
        "nonce": secrets.token_hex(NONCE_BYTES),
        "type": kind,
        "body": body,
    }
    message["mac"] = sign(key, message)
    return message


class NonceCache:
    def __init__(self) -> None:
        self._seen: dict[str, float] = {}

    def check(self, nonce: str, now: float) -> None:
        cutoff = now - REPLAY_WINDOW_S
        self._seen = {k: ts for k, ts in self._seen.items() if ts >= cutoff}
        if nonce in self._seen:
            raise ProtocolError("replayed message")
        self._seen[nonce] = now


def verify_message(
    key: bytes, message: dict[str, Any], cache: NonceCache, now: float | None = None
) -> dict[str, Any]:
    moment = time.time() if now is None else now
    mac = message.get("mac")
    if not isinstance(mac, str) or not hmac.compare_digest(mac, sign(key, message)):
        raise ProtocolError("bad MAC")
    stamp = message.get("ts")
    if not isinstance(stamp, int | float) or abs(moment - stamp) > REPLAY_WINDOW_S:
        raise ProtocolError("stale message")
    nonce = message.get("nonce")
    if not isinstance(nonce, str):
        raise ProtocolError("missing nonce")
    cache.check(nonce, moment)
    body = message.get("body")
    if not isinstance(body, dict):
        raise ProtocolError("malformed body")
    return body


def new_code() -> str:
    return "".join(secrets.choice("0123456789") for _ in range(CODE_DIGITS))


def notify_argv(system: str, title: str, text: str) -> tuple[list[str], dict[str, str]]:
    """How to show one notification. On Windows the words travel only in the env."""
    if system == "Darwin":
        return (
            [
                "osascript",
                "-e",
                "on run argv",
                "-e",
                "display notification (item 2 of argv) with title (item 1 of argv)",
                "-e",
                "end run",
                title,
                text,
            ],
            {},
        )
    if system == "Linux":
        return (["notify-send", title, text], {})
    return (
        [
            "powershell",
            "-NoProfile",
            "-WindowStyle",
            "Hidden",
            "-Command",
            WINDOWS_BALLOON,
        ],
        {NOTIFY_TITLE_ENV: title, NOTIFY_TEXT_ENV: text},
    )


def _notify_flags(system: str) -> int:
    if system != "Windows":
        return 0
    return int(getattr(subprocess, "CREATE_NO_WINDOW", WINDOWS_CREATE_NO_WINDOW))


def banner(lines: list[str]) -> None:
    width = max(len(line) for line in lines) + 4
    print("+" + "-" * width + "+")
    for line in lines:
        print("|  " + line.ljust(width - 2) + "|")
    print("+" + "-" * width + "+", flush=True)


class PortError(ValueError):
    """The serial device answered badly, or the port could not be used."""


def _board_guess(vid: int | None) -> str:
    if vid is None:
        return ""
    return _BOARDS.get(vid, "")


def detect_ports() -> list[dict[str, str]]:
    """Ports the OS can see. `pyserial` is imported only here."""
    try:
        from serial.tools import list_ports
    except ImportError as error:
        raise PortError("pyserial is not installed.") from error
    found: list[dict[str, str]] = []
    for info in list_ports.comports():
        vid = getattr(info, "vid", None)
        pid = getattr(info, "pid", None)
        vid_pid = ""
        if isinstance(vid, int) and not isinstance(vid, bool) and isinstance(pid, int):
            if not isinstance(pid, bool):
                vid_pid = f"{vid:04x}:{pid:04x}"
        description = str(getattr(info, "description", "") or "")
        found.append(
            {
                "port": str(getattr(info, "device", "")),
                "vid_pid": vid_pid,
                "description": description,
                "board_guess": _board_guess(vid if isinstance(vid, int) else None),
            }
        )
    return found


def _bad_text(text: str) -> bool:
    if " " in text or len(text) > VALUE_MAX:
        return True
    return any(ord(char) < CTRL_LIMIT or ord(char) == DELETE_ORD for char in text)


def _parse_reply(buf: bytearray) -> dict[str, Any]:
    if len(buf) > PORT_TEXT_MAX:
        raise PortError("The reply is too large.")
    try:
        parsed = json.loads(bytes(buf).decode("utf-8"))
    except (UnicodeError, ValueError) as error:
        raise PortError("The device did not return JSON.") from error
    if not isinstance(parsed, dict):
        raise PortError("The device did not return a JSON object.")
    return parsed


def _public_spec(spec: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in spec.items() if key != "man_pages"}


def _manual_text(parsed: Any) -> str:
    if isinstance(parsed, dict) and isinstance(parsed.get("man"), str):
        text = " ".join(parsed["man"].split())
        if text:
            return text[:MAN_MAX]
    return NO_MANUAL


def _has_commands(spec: Any) -> bool:
    return isinstance(spec, dict) and isinstance(spec.get("commands"), list)


def _man_from_describe(spec: dict[str, Any], command: str) -> str:
    """A page built from describe when the device has no `? <command>`."""
    note = f"man_unsupported: device has no ? {command}; showing describe info"
    commands = spec.get("commands") if _has_commands(spec) else []
    item = next(
        (
            entry
            for entry in commands
            if isinstance(entry, dict) and entry.get("name") == command
        ),
        None,
    )
    if not isinstance(item, dict):
        body = f"{command}: not in the description"
    else:
        parts = [command]
        doc = item.get("doc") if isinstance(item.get("doc"), str) else ""
        if not doc and isinstance(item.get("description"), str):
            doc = item["description"]
        if doc:
            parts.append(doc[:DOC_MAX])
        args = item.get("args") if isinstance(item.get("args"), list) else []
        for arg in args:
            if isinstance(arg, dict):
                parts.append(_arg_man(arg))
        body = "; ".join(parts)
    return " ".join(f"{note}. {body}".split())[:MAN_MAX]


def _arg_man(arg: dict[str, Any]) -> str:
    name = str(arg.get("name", ""))
    kind = str(arg.get("type", "string"))
    bits = [f"{name}: {kind}"]
    if arg.get("required"):
        bits.append("required")
    low, high = arg.get("min"), arg.get("max")
    if _plain_int(low) and _plain_int(high):
        bits.append(f"{low}-{high}")
    pattern = arg.get("pattern")
    if isinstance(pattern, str) and pattern:
        bits.append(pattern)
    values = arg.get("values")
    if isinstance(values, list) and values:
        bits.append("|".join(str(item) for item in values))
    example = arg.get("example")
    if example is not None:
        bits.append(f"e.g. {example}")
    doc = arg.get("doc")
    if isinstance(doc, str) and doc:
        bits.append(doc[:DOC_MAX])
    return " ".join(bits)


def _plain_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_description(parsed: dict[str, Any]) -> None:
    if not isinstance(parsed.get("name"), str) or not parsed["name"]:
        raise PortError("The description has no name.")
    commands = parsed.get("commands")
    if not isinstance(commands, list):
        raise PortError("The description has no commands.")
    for item in commands:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            raise PortError("A command in the description has no name.")


def _one_arg(spec: dict[str, Any], args: dict[str, Any]) -> str | None:
    name = str(spec["name"])
    if name not in args or args[name] is None:
        if "default" in spec:
            value = spec["default"]
        elif spec.get("required"):
            raise ParamRejected(name)
        else:
            return None
    else:
        value = args[name]
    kind = spec.get("type", "string")
    if kind == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ParamRejected(name)
        low, high = spec.get("min"), spec.get("max")
        if isinstance(low, int) and not isinstance(low, bool) and value < low:
            raise ParamRejected(name)
        if isinstance(high, int) and not isinstance(high, bool) and value > high:
            raise ParamRejected(name)
        text = str(value)
    elif kind == "enum":
        choices = spec.get("values")
        if not isinstance(choices, list) or value not in choices:
            raise ParamRejected(name)
        text = str(value)
    else:
        if not isinstance(value, str):
            raise ParamRejected(name)
        pattern = spec.get("pattern")
        if isinstance(pattern, str):
            if len(pattern) > PATTERN_MAX:
                raise ParamRejected(name)
            try:
                matched = re.fullmatch(pattern, value) is not None
            except re.error as error:
                raise ParamRejected(name) from error
            if not matched:
                raise ParamRejected(name)
        text = value
    if _bad_text(text):
        raise ParamRejected(name)
    return text


def _build_line(
    spec: dict[str, Any], entry: dict[str, Any], command: str, args: dict
) -> bytes:
    if _bad_text(command):
        raise ParamRejected("command")
    described = {
        item["name"]: item
        for item in spec.get("commands", [])
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    }
    item = described.get(command)
    if item is None:
        raise PathDenied(f"{command} is not a command on this device.")
    allowed = entry.get("commands")
    if allowed is not None and command not in allowed:
        raise PathDenied(f"{command} is not allowed on this port.")
    spec_args = item.get("args") or []
    if not isinstance(spec_args, list):
        raise PortError("The command description is unusable.")
    values: list[str] = []
    for arg in spec_args:
        if not isinstance(arg, dict) or not isinstance(arg.get("name"), str):
            raise PortError("The command description is unusable.")
        piece = _one_arg(arg, args)
        if piece is not None:
            values.append(piece)
    line = command if not values else command + " " + " ".join(values)
    raw = (line + "\n").encode("utf-8")
    if len(raw) > PORT_LINE_MAX:
        raise ParamRejected("line")
    return raw


class SerialHub:
    """One open handle per allowed port. The device's `?` text is untrusted."""

    def __init__(self, state_dir: Path, config: dict[str, Any] | None) -> None:
        self.state_dir = state_dir
        self.config = config or {}
        idle = self.config.get("idle_close_s", IDLE_CLOSE_S)
        self.idle_close_s = idle if isinstance(idle, int) else IDLE_CLOSE_S
        self._guard = threading.Lock()
        self._locks: dict[str, threading.Lock] = {}
        self._handles: dict[str, Any] = {}
        self._timers: dict[str, threading.Timer] = {}
        self._generation: dict[str, int] = {}
        self._cache = self._load_cache()

    @staticmethod
    def allowed(
        config: dict[str, Any], port_info: dict[str, Any]
    ) -> dict[str, Any] | None:
        """The allow entry for this port, or None when serial access is denied."""
        vid = str(port_info.get("vid_pid", "")).lower()
        name = str(port_info.get("port", ""))
        for entry in config.get("ports", []):
            if entry.get("vid_pid"):
                if entry["vid_pid"] == vid:
                    return entry
                continue
            if entry.get("port") and entry["port"] == name:
                return entry
        return None

    def list_allowed(self) -> dict[str, Any]:
        """Allowed ports only. Names come from the cache, never a live open."""
        rows = []
        for info in detect_ports():
            if self.allowed(self.config, info) is None:
                continue
            cached = self._cache.get(info["port"], {})
            commands = cached.get("commands") if isinstance(cached, dict) else []
            names = [
                item["name"]
                for item in commands or []
                if isinstance(item, dict) and isinstance(item.get("name"), str)
            ]
            device_name = ""
            if isinstance(cached, dict) and isinstance(cached.get("name"), str):
                device_name = cached["name"]
            rows.append(
                {
                    "port": info["port"],
                    "vid_pid": info["vid_pid"],
                    "description": info["description"],
                    "board_guess": info["board_guess"],
                    "name": device_name,
                    "commands": names,
                }
            )
        return {"ports": rows}

    def describe(self, port: str, refresh: bool = False) -> dict[str, Any]:
        """Ask `?`, cache the JSON, and reuse it until refresh."""
        self._require(port)
        with self._lock_for(port):
            cached = self._cache.get(port)
            if isinstance(cached, dict) and not refresh:
                return _public_spec(cached)
            return self._query_locked(port)

    def man(self, port: str, command: str) -> dict[str, Any]:
        """Ask `? <command>` once and reuse the page from the port cache."""
        self._require(port)
        if _bad_text(command):
            raise ParamRejected("command")
        with self._lock_for(port):
            spec = self._cache.get(port)
            pages = spec.get("man_pages") if isinstance(spec, dict) else None
            if isinstance(pages, dict) and command in pages:
                return {"name": command, "man": pages[command]}
            kept = dict(pages) if isinstance(pages, dict) else {}
            if not isinstance(spec, dict):
                spec = {}
                self._cache[port] = spec
            if not _has_commands(spec):
                try:
                    spec = self._query_locked(port)
                except PortError:
                    pass
                if kept and isinstance(spec, dict):
                    spec["man_pages"] = {**kept, **spec.get("man_pages", {})}
            try:
                parsed = self._retry_locked(
                    port,
                    lambda: self._send_locked(
                        port, f"? {command}\n".encode(), PORT_REPLY_S
                    ),
                )
                text = _manual_text(parsed)
            except PortError:
                text = NO_MANUAL
            if text == NO_MANUAL:
                described = spec if isinstance(spec, dict) else {}
                text = _man_from_describe(described, command)
            if not isinstance(spec, dict):
                spec = {}
                self._cache[port] = spec
            stored = spec.get("man_pages")
            if not isinstance(stored, dict):
                stored = {}
                spec["man_pages"] = stored
            stored[command] = text
            self._save_cache()
            return {"name": command, "man": text}

    def call(
        self,
        port: str,
        command: str,
        args: dict[str, Any],
        timeout_s: float = PORT_REPLY_S,
    ) -> dict[str, Any]:
        """Send one command line. Bad args are rejected before any write."""
        entry = self._require(port)
        with self._lock_for(port):
            spec = self._cache.get(port)
            if not isinstance(spec, dict):
                spec = self._query_locked(port)
            payload = _build_line(spec, entry, command, args)
            return self._retry_locked(
                port, lambda: self._send_locked(port, payload, timeout_s)
            )

    def _require(self, port: str) -> dict[str, Any]:
        info = self._info(port)
        entry = self.allowed(self.config, info)
        if entry is None:
            raise PathDenied(f"Port {port} is not allowed.")
        return entry

    def _info(self, port: str) -> dict[str, str]:
        for info in detect_ports():
            if info["port"] == port:
                return info
        return {"port": port, "vid_pid": "", "description": "", "board_guess": ""}

    def _query_locked(self, port: str) -> dict[str, Any]:
        parsed = self._retry_locked(port, lambda: self._ask_locked(port))
        _validate_description(parsed)
        self._cache[port] = parsed
        self._save_cache()
        return parsed

    def _ask_locked(self, port: str) -> dict[str, Any]:
        return self._send_locked(port, QUERY, PORT_REPLY_S)

    def _send_locked(
        self, port: str, payload: bytes, timeout_s: float
    ) -> dict[str, Any]:
        handle, fresh = self._open_locked(port)
        if fresh:
            time.sleep(PORT_RESET_S)
            handle.reset_input_buffer()
        handle.write(payload)
        flush = getattr(handle, "flush", None)
        if callable(flush):
            flush()
        return self._read_json(handle, timeout_s)

    def _retry_locked(self, port: str, action: Any) -> dict[str, Any]:
        serial_error = self._serial_exception()
        try:
            return action()
        except serial_error:
            self._drop_locked(port)
            try:
                return action()
            except serial_error as error:
                raise PortError(str(error)) from None

    def _open_locked(self, port: str) -> tuple[Any, bool]:
        current = self._handles.get(port)
        if current is not None and getattr(current, "is_open", True):
            self._arm_idle(port)
            return current, False
        serial_mod = self._serial_module()
        opened = serial_mod.Serial(
            port=port,
            baudrate=BAUD,
            timeout=SERIAL_TIMEOUT_S,
            write_timeout=WRITE_TIMEOUT_S,
        )
        self._handles[port] = opened
        self._arm_idle(port)
        return opened, True

    def _read_json(self, handle: Any, timeout_s: float) -> dict[str, Any]:
        deadline = time.monotonic() + timeout_s
        buf = bytearray()
        while time.monotonic() < deadline:
            waiting = int(getattr(handle, "in_waiting", 0) or 0)
            size = waiting if waiting > 0 else 1
            room = PORT_TEXT_MAX + 1 - len(buf)
            if room <= 0:
                raise PortError("The reply is too large.")
            chunk = handle.read(min(size, room))
            if not chunk:
                time.sleep(PORT_POLL_S)
                continue
            for byte in chunk:
                if byte == LINE_FEED:
                    return _parse_reply(buf)
                buf.append(byte)
                if len(buf) > PORT_TEXT_MAX:
                    raise PortError("The reply is too large.")
        raise PortError("The device did not answer in time.")

    def _arm_idle(self, port: str) -> None:
        generation = self._generation.get(port, 0) + 1
        self._generation[port] = generation
        previous = self._timers.pop(port, None)
        if previous is not None:
            previous.cancel()
        timer = threading.Timer(
            self.idle_close_s, self._on_idle, args=(port, generation)
        )
        timer.daemon = True
        self._timers[port] = timer
        timer.start()

    def _on_idle(self, port: str, generation: int) -> None:
        with self._lock_for(port):
            if self._generation.get(port) != generation:
                return
            self._drop_locked(port)

    def _drop_locked(self, port: str) -> None:
        self._generation[port] = self._generation.get(port, 0) + 1
        timer = self._timers.pop(port, None)
        if timer is not None:
            timer.cancel()
        handle = self._handles.pop(port, None)
        if handle is None:
            return
        close = getattr(handle, "close", None)
        if not callable(close):
            return
        try:
            close()
        except OSError:
            return

    def close(self) -> None:
        """Close every open handle so the OS releases the ports."""
        with self._guard:
            ports = list(self._handles)
        for port in ports:
            with self._lock_for(port):
                self._drop_locked(port)

    def _lock_for(self, port: str) -> threading.Lock:
        with self._guard:
            lock = self._locks.get(port)
            if lock is None:
                lock = threading.Lock()
                self._locks[port] = lock
            return lock

    def _load_cache(self) -> dict[str, Any]:
        path = self.state_dir / PORT_CACHE
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return loaded if isinstance(loaded, dict) else {}

    def _save_cache(self) -> None:
        path = self.state_dir / PORT_CACHE
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self._cache), encoding="utf-8")

    def _serial_module(self) -> Any:
        try:
            import serial
        except ImportError as error:
            raise PortError("pyserial is not installed.") from error
        return serial

    def _serial_exception(self) -> type[BaseException]:
        serial_mod = self._serial_module()
        error = getattr(serial_mod, "SerialException", OSError)
        if isinstance(error, type) and issubclass(error, BaseException):
            return error
        return OSError


class Companion:
    """The device side: pairs with desks and answers whitelisted commands."""

    def __init__(
        self,
        name: str,
        state_dir: Path,
        *,
        code: str | None = None,
        simulate: bool = False,
        ask: bool = False,
        allow_clipboard: bool = False,
        skills_path: Path | None = None,
        config: dict[str, Any] | None = None,
        home: Path | None = None,
        service: bool = False,
    ) -> None:
        self.name = name
        self.simulate = simulate
        self.ask = ask
        self.allow_clipboard = allow_clipboard
        self.config = config
        self._home = home
        self.service = service
        self.state_dir = state_dir
        self.code = code or new_code()
        self.failed_attempts = 0
        self.notifications: list[tuple[str, str]] = []
        self._state = state_dir / "pairs.json"
        self._cache = NonceCache()
        self._skills = self._load_skills(skills_path)
        self._local_tools = tools_from_skills(self._skills)
        if config is not None:
            self._local_tools.update(config["local_tools"])
        self._pairs = self._load_pairs()
        self._pairs_mtime = self._pairs_stamp()
        write_pending_code(self.state_dir, self.code)
        self.hub = SerialHub(state_dir, config)

    # ---- state ------------------------------------------------------------

    def _pairs_stamp(self) -> float | None:
        try:
            return self._state.stat().st_mtime
        except OSError:
            return None

    def _reload_pairs(self) -> None:
        """Pick up a desk removed by the TUI without restarting."""
        stamp = self._pairs_stamp()
        if stamp is None or stamp == self._pairs_mtime:
            return
        self._pairs = self._load_pairs()
        self._pairs_mtime = stamp

    def _sync_code(self) -> None:
        """Adopt a 6-digit code the TUI wrote into pending-code."""
        path = self.state_dir / PENDING_CODE
        try:
            text = path.read_text(encoding="utf-8").strip()
        except OSError:
            return
        if len(text) == CODE_DIGITS and text.isdigit() and text != self.code:
            self.code = text

    def _load_pairs(self) -> dict[str, str]:
        try:
            loaded = json.loads(self._state.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return loaded if isinstance(loaded, dict) else {}

    def _save_pairs(self) -> None:
        self._state.parent.mkdir(parents=True, exist_ok=True)
        self._state.write_text(json.dumps(self._pairs), encoding="utf-8")
        os.chmod(self._state, 0o600)
        self._pairs_mtime = self._pairs_stamp()

    @staticmethod
    def _load_skills(path: Path | None) -> dict[str, dict[str, Any]]:
        if path is None or not path.is_file():
            return {}
        with path.open("rb") as handle:
            loaded = tomllib.load(handle)
        skills = loaded.get("skill", {})
        return {
            name: item
            for name, item in skills.items()
            if isinstance(item, dict) and isinstance(item.get("argv"), list)
        }

    def capabilities(self) -> list[str]:
        if self.config is not None:
            return list(self.config["allow"])
        caps = list(BASE_CAPS)
        if self.allow_clipboard:
            caps += CLIPBOARD_CAPS
        if self._skills:
            caps += SKILL_CAPS
        return caps

    # ---- connection -------------------------------------------------------

    async def handle(self, socket_) -> None:
        """One websocket connection: hello, then pair or commands."""
        remote = getattr(socket_, "remote_address", None)
        host = remote[0] if isinstance(remote, tuple) and remote else ""
        if host and not peer_allowed(str(host)):
            await socket_.close()
            return
        self._reload_pairs()
        try:
            first = json.loads(await socket_.recv())
        except (ValueError, OSError):
            return
        desk_id = first.get("desk_id") if isinstance(first, dict) else None
        client_nonce = first.get("nonce") if isinstance(first, dict) else None
        if not isinstance(desk_id, str) or not _is_hex(client_nonce):
            return
        server_nonce = secrets.token_hex(NONCE_BYTES)
        known = desk_id in self._pairs
        if not known:
            self._sync_code()
            banner([f"Pairing request for {self.name}", f"Code: {self.code}"])
            write_pending_code(self.state_dir, self.code)
        await socket_.send(
            json.dumps(
                {
                    "type": "hello",
                    "name": self.name,
                    "version": VERSION,
                    "caps": self.capabilities(),
                    "sim": self.simulate,
                    "nonce": server_nonce,
                    "paired": known,
                }
            )
        )
        async for raw in socket_:
            try:
                message = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(message, dict):
                continue
            reply = await self._dispatch(message, desk_id, server_nonce, client_nonce)
            await socket_.send(json.dumps(reply))

    async def _dispatch(
        self,
        message: dict[str, Any],
        desk_id: str,
        server_nonce: str,
        client_nonce: str,
    ) -> dict[str, Any]:
        if message.get("type") == "pair":
            return self._pair(message, desk_id, server_nonce, client_nonce)
        if message.get("type") == "command":
            return await self._command(message, desk_id)
        return {"type": "error", "reason": "unknown message type"}

    def _pair(
        self,
        message: dict[str, Any],
        desk_id: str,
        server_nonce: str,
        client_nonce: str,
    ) -> dict[str, Any]:
        self._sync_code()
        key = derive_key(self.code, server_nonce, client_nonce)
        expected = pair_proof(key, PROOF_CLIENT, server_nonce, client_nonce)
        proof = message.get("proof")
        if not isinstance(proof, str) or not hmac.compare_digest(proof, expected):
            self.failed_attempts += 1
            if self.failed_attempts >= MAX_ATTEMPTS:
                self.code, self.failed_attempts = new_code(), 0
                write_pending_code(self.state_dir, self.code)
                banner([f"Too many wrong codes. New code: {self.code}"])
            return {"type": "error", "reason": "The code was not accepted."}
        self._pairs[desk_id] = key.hex()
        self._save_pairs()
        pending = self.state_dir / PENDING_CODE
        pending.unlink(missing_ok=True)
        self.failed_attempts = 0
        banner([f"Paired with a desk. {self.name} will now obey it."])
        return {
            "type": "paired",
            "proof": pair_proof(key, PROOF_SERVER, server_nonce, client_nonce),
        }

    async def _command(self, message: dict[str, Any], desk_id: str) -> dict[str, Any]:
        stored = self._pairs.get(desk_id)
        if stored is None:
            return {"type": "error", "reason": "This desk is not paired."}
        key = bytes.fromhex(stored)
        try:
            body = verify_message(key, message, self._cache)
        except ProtocolError as error:
            return {"type": "error", "reason": str(error)}
        command = body.get("command")
        args = body.get("args") if isinstance(body.get("args"), dict) else {}
        reply: dict[str, Any] = {"re": message["id"]}
        if command != UPDATE_COMMAND and command not in self.capabilities():
            return {
                "type": "error",
                "code": "denied",
                "reason": f"{command} is not available here.",
            }
        if (
            self.ask
            and not _serial_is_read(str(command), args)
            and not await self._approved(str(command), args)
        ):
            reply.update(ok=False, error="The person at this device said no.")
            return make_message(key, "result", reply)
        try:
            reply.update(ok=True, **await self._run(str(command), args))
        except (PathDenied, ParamRejected) as error:
            return {"type": "error", "code": "denied", "reason": str(error)}
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            reply.update(ok=False, error=str(error))
        return make_message(key, "result", reply)

    async def _approved(self, command: str, args: dict[str, Any]) -> bool:
        prompt = f"Allow {command} {json.dumps(args)[:TEXT_MAX]}? [y/N] "
        answer = await asyncio.to_thread(input, prompt)
        return answer.strip().lower() in {"y", "yes"}

    # ---- commands ---------------------------------------------------------

    async def _run(self, command: str, args: dict[str, Any]) -> dict[str, Any]:
        text = str(args.get("text", ""))[:TEXT_MAX]
        if command == "ping":
            return {
                "pong": True,
                "version": VERSION,
                "tools_hash": self._tools_hash(),
            }
        if command == "info":
            mode = path_mode_of(self.config) if self.config is not None else "home"
            return {
                "name": self.name,
                "version": VERSION,
                "platform": platform.system(),
                "os": platform.system(),
                "path_mode": mode,
                "caps": self.capabilities(),
                "text": f"{self.name} is ready.",
                "tools_hash": self._tools_hash(),
                "companion_version": COMPANION_VERSION,
                "can_update": True,
            }
        if command == "list_tools":
            return self._list_tools()
        if command == "list_paths":
            space = self._space()
            return {"mode": path_mode_of(space.config), "paths": space.list_paths()}
        if command == "list_dir":
            return self._list_dir(str(args.get("path", "")))
        if command == "read_file":
            return self._read_file(args)
        if command == "write_file":
            return self._write_file(args)
        if command == "mkdir":
            self._mkdir(str(args.get("path", "")))
            return {"created": True}
        if command == "move":
            self._move(str(args.get("path", "")), str(args.get("to", "")))
            return {"moved": True}
        if command == "copy":
            self._copy(str(args.get("path", "")), str(args.get("to", "")))
            return {"copied": True}
        if command == "delete":
            self._delete(str(args.get("path", "")))
            return {"deleted": True}
        if command in ("call_tool", "run_skill"):
            return await self._call_tool(command, args)
        if command == "notify":
            title = str(args.get("title", self.name))[:TITLE_MAX]
            await asyncio.to_thread(self.notify, title, text)
            return {"delivered": True}
        if command == "show_text":
            title = f"Message for {self.name}"
            banner([f"{title}:", text])
            await asyncio.to_thread(self.notify, title, text)
            return {"delivered": True}
        if command == "clipboard_get":
            return {"text": (await asyncio.to_thread(self._clipboard_get))[:TEXT_MAX]}
        if command == "clipboard_set":
            await asyncio.to_thread(self._clipboard_set, text)
            return {"delivered": True}
        if command == UPDATE_COMMAND:
            return _run_update(self.state_dir, args, restart_service)
        if command == "list_skills":
            return {"skills": sorted(self._skills)}
        if command == "list_ports":
            return await asyncio.to_thread(self.hub.list_allowed)
        if command == "describe_port":
            port_name = str(args.get("port", ""))
            refresh = args.get("refresh") is True
            found = await asyncio.to_thread(self.hub.describe, port_name, refresh)
            return {
                "port": port_name,
                "name": found.get("name", ""),
                "commands": found.get("commands", []),
            }
        if command == "port_call":
            call_args = args.get("args") if isinstance(args.get("args"), dict) else {}
            parsed = await asyncio.to_thread(
                self.hub.call,
                str(args.get("port", "")),
                str(args.get("command", "")),
                call_args,
            )
            return {"reply": parsed}
        if command == PORT_MAN:
            found = await asyncio.to_thread(
                self.hub.man,
                str(args.get("port", "")),
                str(args.get("command", "")),
            )
            return {"name": found.get("name", ""), "man": found.get("man", "")}
        raise ValueError(f"{command} is not available here.")

    def _space(self) -> PathSpace:
        config = self.config
        if config is None:
            config = load_config("[paths]\nvirtual = false\n")
        return PathSpace(config, home=self._home)

    def _tools_hash(self) -> str:
        """Hash of allowed tools, their schemas, and the visible ports."""
        listed = self._list_tools()
        ports: list[Any] = []
        if "list_ports" in set(self.capabilities()):
            try:
                found = self.hub.list_allowed()
            except (OSError, PathDenied, ValueError):
                found = {}
            raw = found.get("ports") if isinstance(found, dict) else None
            if isinstance(raw, list):
                ports = raw
        blob = {
            "tools": listed.get("tools", []),
            "local_tools": listed.get("local_tools", []),
            "ports": ports,
        }
        raw_text = json.dumps(blob, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw_text.encode("utf-8")).hexdigest()

    def _list_tools(self) -> dict[str, Any]:
        allowed = set(self.capabilities())
        tools = [
            {"name": name, "class": TOOL_CLASS.get(name, "act")}
            for name in self.capabilities()
        ]
        show_local = "call_tool" in allowed or "run_skill" in allowed
        local = []
        if show_local:
            local = [
                {
                    "name": name,
                    "description": item["description"],
                    "params": item["params"],
                }
                for name, item in sorted(self._local_tools.items())
            ]
        return {"tools": tools, "local_tools": local}

    def _list_dir(self, path: str) -> dict[str, Any]:
        space = self._space()
        return {"entries": space.list_dir(path), "note": ""}

    def _read_file(self, args: dict[str, Any]) -> dict[str, Any]:
        space = self._space()
        path = str(args.get("path", ""))
        offset = args.get("offset", 0)
        limit = args.get("limit")
        cap = None if limit is None else int(limit)
        if str(args.get("encoding", "")) == ENCODING_BASE64:
            raw = space.read_bytes(path, int(offset or 0), cap)
            coded = base64.b64encode(raw).decode("ascii")
            return {"encoding": ENCODING_BASE64, "data": coded, "note": ""}
        text = space.read_file(path, int(offset or 0), cap)
        return {"text": text, "note": ""}

    def _write_file(self, args: dict[str, Any]) -> dict[str, Any]:
        space = self._space()
        path = str(args.get("path", ""))
        space.require_writable(path)
        data = str(args.get("text", "")).encode("utf-8")
        if len(data) > WRITE_FILE_MAX:
            raise PathDenied("Too large.")
        target = space.resolve_new(path)
        if target.is_dir():
            raise PathDenied("That path is a folder.")
        overwrite = args.get("overwrite") is True
        if target.exists() and not overwrite:
            raise PathDenied("File exists.")
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_bytes(data)
        os.replace(temporary, target)
        return {"path": path, "bytes": len(data)}

    def _mkdir(self, path: str) -> None:
        space = self._space()
        space.require_writable(path)
        target = space.resolve_new(path)
        if target.exists():
            raise PathDenied("That path already exists.")
        if not target.parent.is_dir():
            raise PathDenied("The parent folder does not exist.")
        target.mkdir()

    def _move(self, path: str, destination: str) -> None:
        space = self._space()
        space.require_writable(path)
        space.require_writable(destination)
        source = space.resolve(path)
        target = space.resolve_new(destination)
        if target.exists():
            raise PathDenied("The destination already exists.")
        source.rename(target)

    def _copy(self, path: str, destination: str) -> None:
        space = self._space()
        space.require_writable(destination)
        source = space.resolve(path)
        target = space.resolve_new(destination)
        if target.exists():
            raise PathDenied("The destination already exists.")
        if source.is_dir():
            shutil.copytree(source, target)
            return
        if not target.parent.is_dir():
            raise PathDenied("The parent folder does not exist.")
        shutil.copy2(source, target)

    def _delete(self, path: str) -> None:
        space = self._space()
        space.require_writable(path)
        if space.is_root(path):
            raise PathDenied("A mount root cannot be deleted.")
        target = space.resolve(path)
        if target.is_dir():
            if any(target.iterdir()):
                raise PathDenied("The folder is not empty.")
            target.rmdir()
            return
        target.unlink()

    async def _call_tool(self, command: str, args: dict[str, Any]) -> dict[str, Any]:
        name = str(args.get("name", ""))
        values = args.get("args") if isinstance(args.get("args"), dict) else {}
        if command == "run_skill":
            if name not in self._skills:
                raise ValueError(f"No skill named {name}.")
            name = f"skill:{name}"
        tool = self._local_tools.get(name)
        if tool is None:
            raise PathDenied("That tool is not available.")
        argv = bind_argv(tool["argv"], tool["params"], values)
        return await asyncio.to_thread(self._run_argv, argv)

    def _run_argv(self, argv: list[str]) -> dict[str, Any]:
        done = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=SKILL_TIMEOUT_S,
            shell=False,
            check=False,
        )
        output = (done.stdout + done.stderr)[:OUTPUT_MAX]
        return {"exit": done.returncode, "output": output}

    def notify(self, title: str, text: str) -> None:
        self.notifications.append((title, text))
        if self.simulate:
            banner([f"[SIM] {title}", text])
            return
        system = platform.system()
        argv, extra = notify_argv(system, title, text)
        try:
            subprocess.run(
                argv,
                check=True,
                timeout=SKILL_TIMEOUT_S,
                env={**os.environ, **extra} if extra else None,
                creationflags=_notify_flags(system),
            )
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"notify failed: {exc}", file=sys.stderr)
            banner([title, text])

    def _clipboard_get(self) -> str:
        if not self.allow_clipboard:
            raise ValueError("The clipboard is disabled on this companion.")
        argv = clipboard_argv(write=False)
        done = subprocess.run(
            argv, capture_output=True, text=True, timeout=SKILL_TIMEOUT_S, check=True
        )
        return done.stdout

    def _clipboard_set(self, text: str) -> None:
        if not self.allow_clipboard:
            raise ValueError("The clipboard is disabled on this companion.")
        argv = clipboard_argv(write=True)
        subprocess.run(argv, input=text, text=True, timeout=SKILL_TIMEOUT_S, check=True)


def _is_hex(value: Any) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{2,128}", value))


def local_ip() -> str:
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("10.255.255.255", 1))
        return probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        probe.close()


async def advertise(companion: Companion, port: int, address: str):
    """Publish `_agentic._tcp.local.` so desks can find this companion."""
    from zeroconf import ServiceInfo
    from zeroconf.asyncio import AsyncZeroconf

    label = re.sub(r"[^A-Za-z0-9 _-]", "", companion.name).strip() or "companion"
    info = ServiceInfo(
        SERVICE_TYPE,
        f"{label}.{SERVICE_TYPE}",
        addresses=[socket.inet_aton(address)],
        port=port,
        properties={
            "name": companion.name,
            "version": VERSION,
            "caps": ",".join(companion.capabilities()),
            "sim": "1" if companion.simulate else "0",
        },
    )
    zeroconf = AsyncZeroconf()
    await zeroconf.async_register_service(info)
    return zeroconf


def _config_for(args: argparse.Namespace) -> dict[str, Any] | None:
    """The config file, or None when the companion is started the old way."""
    chosen = args.config
    if not chosen:
        candidate = Path(args.state_dir).expanduser() / CONFIG_NAME
        chosen = str(candidate) if candidate.is_file() else ""
    if not chosen:
        return None
    path = Path(chosen).expanduser()
    if not path.is_file():
        raise ConfigError(f"No config file at {path}.")
    return load_config(path.read_text(encoding="utf-8"))


async def run(args: argparse.Namespace) -> None:
    from websockets.asyncio.server import serve

    config = _config_for(args)
    default_name = f"{platform.node()} companion"
    named = config is not None and config["name"] and args.name == default_name
    if named:
        args.name = str(config["name"])
    if args.port is None:
        args.port = int(config["port"]) if config and config["port"] else DEFAULT_PORT
    companion = Companion(
        args.name,
        Path(args.state_dir).expanduser(),
        code=args.code,
        simulate=args.simulate,
        ask=args.ask,
        allow_clipboard=args.allow_clipboard,
        skills_path=Path(args.skills) if args.skills else default_skills_path(),
        config=config,
        service=args.service,
    )
    async with serve(
        companion.handle, args.host, args.port, max_size=MAX_FRAME
    ) as server:
        port = server.sockets[0].getsockname()[1]
        address = args.advertise_ip or local_ip()
        zeroconf = (
            None if args.no_advertise else await advertise(companion, port, address)
        )
        banner(
            [
                f"{companion.name} listening on port {port}",
                f"Advertised address: {address}:{port}",
                f"Pairing code: {companion.code}",
                "Pair it from the desk app: Devices > Discover.",
            ]
        )
        try:
            await asyncio.Future()
        finally:
            if zeroconf is not None:
                await zeroconf.async_close()


def _xml(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render_plist(program: list[str], log_path: Path) -> str:
    """A LaunchAgent that runs the companion at login and keeps it alive."""
    arguments = "\n".join(f"    <string>{_xml(part)}</string>" for part in program)
    log = _xml(str(log_path))
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
        '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
        '<plist version="1.0">\n'
        "<dict>\n"
        "  <key>Label</key>\n"
        f"  <string>{PLIST_LABEL}</string>\n"
        "  <key>ProgramArguments</key>\n"
        "  <array>\n"
        f"{arguments}\n"
        "  </array>\n"
        "  <key>RunAtLoad</key>\n"
        "  <true/>\n"
        "  <key>KeepAlive</key>\n"
        "  <true/>\n"
        "  <key>StandardOutPath</key>\n"
        f"  <string>{log}</string>\n"
        "  <key>StandardErrorPath</key>\n"
        f"  <string>{log}</string>\n"
        "</dict>\n"
        "</plist>\n"
    )


def render_unit(program: list[str]) -> str:
    """A user systemd unit. Restart=on-failure, no admin."""
    command = " ".join(shlex.quote(part) for part in program)
    return (
        "[Unit]\n"
        "Description=Agentic companion\n"
        "\n"
        "[Service]\n"
        f"ExecStart={command}\n"
        "Restart=on-failure\n"
        "\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )


def render_task_args(command: str) -> list[str]:
    """schtasks argv for a per-user logon task. No admin."""
    return [
        "schtasks",
        "/Create",
        "/TN",
        TASK_NAME,
        "/SC",
        "ONLOGON",
        "/RL",
        "LIMITED",
        "/TR",
        command,
        "/F",
    ]


def windows_command(program: list[str]) -> str:
    return " ".join(f'"{part}"' for part in program)


def _run(argv: list[str]) -> None:
    """The one place install and status start an OS command."""
    subprocess.run(argv, check=True)


def service_program(uv: str, script: Path, config: Path) -> list[str]:
    return [uv, "run", "--script", str(script), "--config", str(config), "--service"]


def write_pending_code(state_dir: Path, code: str) -> None:
    """The pairing code for a service that has no terminal. Mode 0600."""
    state_dir.mkdir(parents=True, exist_ok=True)
    path = state_dir / PENDING_CODE
    path.write_text(code + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def new_code_file(state_dir: Path) -> str:
    """Write a fresh pairing code and return it. The running companion adopts it."""
    code = new_code()
    write_pending_code(state_dir, code)
    return code


def show_code(state_dir: Path) -> str:
    """The waiting pairing code. It stays until a desk pairs."""
    path = state_dir / PENDING_CODE
    if not path.is_file():
        raise ConfigError("No pairing code is waiting.")
    return path.read_text(encoding="utf-8").strip()


def read_pairs(state_dir: Path) -> list[dict[str, str]]:
    """Paired desks as short ids. The pairing keys stay in the file."""
    path = state_dir / "pairs.json"
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(loaded, dict):
        return []
    return [{"id": str(desk_id)[:PAIR_ID_CHARS]} for desk_id in loaded]


def forget_pair(state_dir: Path, short_id: str) -> None:
    """Drop every desk whose id starts with this short id."""
    path = state_dir / "pairs.json"
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(loaded, dict):
        return
    kept = {
        desk_id: key
        for desk_id, key in loaded.items()
        if str(desk_id)[:PAIR_ID_CHARS] != short_id
    }
    path.write_text(json.dumps(kept), encoding="utf-8")
    os.chmod(path, 0o600)


def _probe(argv: list[str]) -> subprocess.CompletedProcess[bytes]:
    """Run one status command and keep its output. Nothing is printed."""
    return subprocess.run(argv, capture_output=True, check=False)


def service_state(home: Path | None = None) -> str:
    """running, installed, or absent. Tests pass home so the real home is untouched."""
    root = home or Path.home()
    system = platform.system()
    if system == DARWIN:
        plist = root / "Library" / "LaunchAgents" / f"{PLIST_LABEL}.plist"
        if not plist.is_file():
            return STATE_ABSENT
        result = _probe(["launchctl", "print", f"gui/{os.getuid()}/{PLIST_LABEL}"])
        return STATE_RUNNING if result.returncode == 0 else STATE_INSTALLED
    if system == WINDOWS:
        result = _probe(["schtasks", "/Query", "/TN", TASK_NAME, "/FO", "LIST"])
        if result.returncode != 0:
            return STATE_ABSENT
        text = result.stdout.decode("utf-8", "replace")
        return STATE_RUNNING if "Running" in text else STATE_INSTALLED
    unit = root / ".config" / "systemd" / "user" / f"{UNIT_NAME}.service"
    if not unit.is_file():
        return STATE_ABSENT
    result = _probe(["systemctl", "--user", "is-active", UNIT_NAME])
    active = result.stdout.decode("utf-8", "replace").strip() == "active"
    return STATE_RUNNING if active else STATE_INSTALLED


def restart_commands() -> list[list[str]]:
    """How this machine restarts AgenticCompanion. Nothing is launched here."""
    system = platform.system()
    if system == WINDOWS:
        return [
            ["schtasks", "/End", "/TN", TASK_NAME],
            ["schtasks", "/Run", "/TN", TASK_NAME],
        ]
    if system == DARWIN:
        target = f"gui/{os.getuid()}/{PLIST_LABEL}"
        return [["launchctl", "kickstart", "-k", target]]
    return [["systemctl", "--user", "restart", UNIT_NAME]]


def restart_service() -> bool:
    """Ask the OS to stop the companion service and start it again."""
    for argv in restart_commands():
        _run(argv)
    return True


def probe_running(port: int, host: str = "127.0.0.1") -> bool:
    """True when something accepts TCP on the companion port."""
    try:
        with socket.create_connection((host, port), timeout=PROBE_TIMEOUT_S):
            return True
    except OSError:
        return False


def ensure_copy(config_path: Path) -> None:
    """Add copy when a file write tool is already allowed."""
    if not config_path.is_file():
        return
    config = load_config(config_path.read_text(encoding="utf-8"))
    allow = list(config["allow"])
    if "copy" in allow:
        return
    writes = ("write_file", "mkdir", "move", "delete")
    if not any(name in allow for name in writes):
        return
    if "delete" in allow:
        allow.insert(allow.index("delete") + 1, "copy")
    else:
        allow.append("copy")
    config["allow"] = tuple(allow)
    config_path.write_text(dump_config(config), encoding="utf-8")


def ensure_port_man(config_path: Path) -> None:
    """Add port_man when list_ports, describe_port or port_call is already allowed."""
    if not config_path.is_file():
        return
    config = load_config(config_path.read_text(encoding="utf-8"))
    allow = list(config["allow"])
    if PORT_MAN in allow:
        return
    serial = ("list_ports", "describe_port", PORT_CALL)
    present = [name for name in serial if name in allow]
    if not present:
        return
    if PORT_CALL in allow:
        allow.insert(allow.index(PORT_CALL) + 1, PORT_MAN)
    else:
        allow.append(PORT_MAN)
    config["allow"] = tuple(allow)
    config_path.write_text(dump_config(config), encoding="utf-8")


def begin_update(state_dir: Path, version: str, files: list[dict[str, Any]]) -> None:
    """Clear the staging folder and remember the expected hashes."""
    staging = state_dir / UPDATE_STAGING
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    clean: list[dict[str, Any]] = []
    for item in files:
        name = str(item.get("name", ""))
        if name in UPDATE_KEEP or name not in UPDATE_FILES:
            raise ValueError(f"Refusing to replace {name}.")
        clean.append(
            {
                "name": name,
                "sha256": str(item.get("sha256", "")),
                "size": int(item.get("size", 0)),
            }
        )
    manifest = {"version": version, "files": clean}
    (staging / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def write_update_chunk(state_dir: Path, name: str, offset: int, data: bytes) -> None:
    """Write one slice of a staged file. Names outside the two scripts are refused."""
    if name not in UPDATE_FILES:
        raise ValueError(f"Refusing to replace {name}.")
    target = state_dir / UPDATE_STAGING / name
    target.parent.mkdir(parents=True, exist_ok=True)
    mode = "r+b" if target.exists() else "w+b"
    with target.open(mode) as handle:
        handle.seek(max(int(offset), 0))
        handle.write(data)


def finish_update(
    state_dir: Path, restart: Callable[[], bool], *, paired: bool = True
) -> dict[str, Any]:
    """Check hashes, swap the scripts, restart. A failed start restores the backup."""
    if not paired:
        raise ValueError("This desk is not paired.")
    staging = state_dir / UPDATE_STAGING
    manifest = json.loads((staging / "manifest.json").read_text(encoding="utf-8"))
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        raise ValueError("The update is empty.")
    for item in files:
        name = str(item.get("name", ""))
        if name in UPDATE_KEEP or name not in UPDATE_FILES:
            raise ValueError(f"Refusing to replace {name}.")
        data = (staging / name).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if len(data) != int(item.get("size", -1)) or digest != item.get("sha256"):
            raise ValueError("The file hash does not match.")
    backup = state_dir / UPDATE_BACKUP
    if backup.exists():
        shutil.rmtree(backup)
    backup.mkdir()
    for item in files:
        name = str(item["name"])
        current = state_dir / name
        if current.is_file():
            shutil.copy2(current, backup / name)
        shutil.copy2(staging / name, current)
    if not restart():
        _restore_backup(state_dir, files)
        raise ValueError(
            "The new companion did not start. The previous copy was restored."
        )
    return {"version": str(manifest.get("version", "")), "restarted": True}


def _restore_backup(state_dir: Path, files: list[dict[str, Any]]) -> None:
    backup = state_dir / UPDATE_BACKUP
    for item in files:
        name = str(item.get("name", ""))
        saved = backup / name
        target = state_dir / name
        if saved.is_file():
            shutil.copy2(saved, target)
        elif target.is_file():
            target.unlink()


def _run_update(
    state_dir: Path, args: dict[str, Any], restart: Callable[[], bool]
) -> dict[str, Any]:
    op = str(args.get("op", ""))
    if op == "begin":
        files = args.get("files")
        if not isinstance(files, list):
            raise ValueError("The update is empty.")
        begin_update(state_dir, str(args.get("version", "")), files)
        return {"staged": True}
    if op == "chunk":
        raw = args.get("data")
        if not isinstance(raw, str):
            raise ValueError("The update chunk is empty.")
        write_update_chunk(
            state_dir,
            str(args.get("name", "")),
            int(args.get("offset", 0)),
            base64.b64decode(raw, validate=True),
        )
        return {"written": True}
    if op == "finish":
        return finish_update(state_dir, restart)
    raise ValueError("Unknown update step.")


def install_service(
    state_dir: Path,
    config_path: Path | None = None,
    *,
    home: Path | None = None,
    script_source: Path | None = None,
) -> None:
    """Copy the script into the state dir and register the per-user service."""
    uv = shutil.which("uv")
    if not uv:
        raise ConfigError("uv was not found on PATH. Install uv, then try again.")
    state_dir.mkdir(parents=True, exist_ok=True)
    source = script_source or Path(__file__)
    target = state_dir / INSTALLED_SCRIPT
    shutil.copy2(source, target)
    tui = source.with_name(TUI_SCRIPT)
    installed_tui = state_dir / TUI_SCRIPT
    if tui.is_file() and tui.resolve() != installed_tui.resolve():
        shutil.copy2(tui, installed_tui)
    config = config_path or (state_dir / CONFIG_NAME)
    if not config.is_file():
        config.write_text(CONFIG_EXAMPLE, encoding="utf-8")
    ensure_port_man(config)
    ensure_copy(config)
    program = service_program(uv, target, config)
    root = home or Path.home()
    system = platform.system()
    if system == DARWIN:
        plist = root / "Library" / "LaunchAgents" / f"{PLIST_LABEL}.plist"
        plist.parent.mkdir(parents=True, exist_ok=True)
        plist.write_text(render_plist(program, state_dir / LOG_NAME), encoding="utf-8")
        _run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(plist)])
        return
    if system == WINDOWS:
        try:
            _run(render_task_args(windows_command(program)))
        except subprocess.CalledProcessError:
            raise ConfigError(WINDOWS_ADMIN_HINT) from None
        _run(["schtasks", "/Run", "/TN", TASK_NAME])
        return
    unit_dir = root / ".config" / "systemd" / "user"
    unit_dir.mkdir(parents=True, exist_ok=True)
    (unit_dir / f"{UNIT_NAME}.service").write_text(
        render_unit(program), encoding="utf-8"
    )
    _run(["systemctl", "--user", "daemon-reload"])
    _run(["systemctl", "--user", "enable", "--now", UNIT_NAME])
    user = os.environ.get("USER", "")
    print(f"To keep it running without a login: loginctl enable-linger {user}")


def uninstall_service(home: Path | None = None) -> None:
    """Remove the per-user service. The state dir stays."""
    root = home or Path.home()
    system = platform.system()
    if system == DARWIN:
        plist = root / "Library" / "LaunchAgents" / f"{PLIST_LABEL}.plist"
        _run(["launchctl", "bootout", f"gui/{os.getuid()}", str(plist)])
        plist.unlink(missing_ok=True)
        return
    if system == WINDOWS:
        _run(["schtasks", "/Delete", "/TN", TASK_NAME, "/F"])
        return
    _run(["systemctl", "--user", "disable", "--now", UNIT_NAME])
    unit = root / ".config" / "systemd" / "user" / f"{UNIT_NAME}.service"
    unit.unlink(missing_ok=True)
    _run(["systemctl", "--user", "daemon-reload"])


def service_status() -> None:
    """Ask the OS whether the per-user service is loaded."""
    system = platform.system()
    if system == DARWIN:
        _run(["launchctl", "print", f"gui/{os.getuid()}/{PLIST_LABEL}"])
        return
    if system == WINDOWS:
        _run(["schtasks", "/Query", "/TN", TASK_NAME])
        return
    _run(["systemctl", "--user", "status", UNIT_NAME])


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Agentic companion")
    parser.add_argument("--name", default=f"{platform.node()} companion")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--simulate", action="store_true", help="demo mode: SIM badge")
    parser.add_argument(
        "--ask", action="store_true", help="ask here before each command"
    )
    parser.add_argument("--allow-clipboard", action="store_true")
    parser.add_argument(
        "--skills", default=None, help="skills file (default: one that fits this OS)"
    )
    parser.add_argument(
        "--advertise-ip", default=None, help="address to advertise (default: detected)"
    )
    parser.add_argument("--state-dir", default="~/.agentic-companion")
    parser.add_argument("--code", default=None, help="fixed pairing code (testing)")
    parser.add_argument("--no-advertise", action="store_true")
    parser.add_argument(
        "--config", default=None, help="companion.toml (default: state dir)"
    )
    parser.add_argument(
        "--print-config-example",
        action="store_true",
        help="write a commented companion.toml to stdout",
    )
    parser.add_argument(
        "--service", action="store_true", help="running without a terminal"
    )
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("install-service")
    commands.add_parser("uninstall-service")
    commands.add_parser("service-status")
    commands.add_parser("show-code")
    args = parser.parse_args(argv)
    if args.ask and args.service:
        parser.error("--ask is refused when running as a service")
    if not NAME_PATTERN.fullmatch(args.name):
        parser.error("--name: letters, digits, spaces, . _ ' - only (max 60)")
    return args


if __name__ == "__main__":
    try:
        parsed = parse_args()
        if parsed.print_config_example:
            sys.stdout.write(CONFIG_EXAMPLE)
            sys.exit(0)
        state = Path(parsed.state_dir).expanduser()
        if parsed.command == "install-service":
            install_service(
                state, Path(parsed.config).expanduser() if parsed.config else None
            )
            sys.exit(0)
        if parsed.command == "uninstall-service":
            uninstall_service()
            sys.exit(0)
        if parsed.command == "service-status":
            service_status()
            sys.exit(0)
        if parsed.command == "show-code":
            print(show_code(state))
            sys.exit(0)
        asyncio.run(run(parsed))
    except KeyboardInterrupt:
        sys.exit(0)
    except ConfigError as error:
        print(error, file=sys.stderr)
        sys.exit(1)
