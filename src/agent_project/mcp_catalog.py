"""MCP servers the owner or the agent added. Env entries stay locked."""

import json
import os
import shlex
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from agent_project.consts import (
    MAX_MCP_ARG_CHARS,
    MAX_MCP_ARG_COUNT,
    MAX_MCP_COMMAND_CHARS,
    MAX_MCP_CWD_CHARS,
    MAX_MCP_NAME_CHARS,
    MAX_MCP_URL_CHARS,
    MCP_CATALOG_FILE_NAME,
    MCP_DESK_NAME,
    MCP_FORBIDDEN_BIND_HOSTS,
    MCP_TRANSPORT_STDIO,
    MCP_TRANSPORTS,
)

_ENV_SERVERS = "MCP_SERVERS"
_LOCKED = "That server is set in MCP_SERVERS and cannot be changed."
_catalog_file: Path | None = None
_extra: dict[str, "McpRecord"] = {}


@dataclass(frozen=True)
class McpRecord:
    """One MCP server the agent may call."""

    name: str
    transport: str
    command: str
    args: tuple[str, ...]
    cwd: str | None
    url: str
    locked: bool


def use_catalog(path: Path | None) -> None:
    """Point server storage at one file. None uses mcp-servers.json in the cwd."""
    global _catalog_file
    _catalog_file = path


def catalog_override() -> Path | None:
    """The file set by use_catalog, or None when the cwd file is in use."""
    return _catalog_file


def catalog_path() -> Path:
    if _catalog_file is not None:
        return _catalog_file
    return Path.cwd() / MCP_CATALOG_FILE_NAME


def remember_stdio(
    name: str,
    command: str,
    args: list[str],
    cwd: str | None = None,
) -> None:
    """Keep a stdio server for this process. Tests use this."""
    _extra[name] = McpRecord(
        name,
        MCP_TRANSPORT_STDIO,
        command,
        tuple(args),
        cwd,
        "",
        False,
    )


def clear_stdio() -> None:
    _extra.clear()


def records() -> list[McpRecord]:
    """Saved servers, then process extras, then locked env servers."""
    merged = {item.name: item for item in _saved_records()}
    for name, item in _extra.items():
        merged[name] = item
    for item in _env_records():
        merged[item.name] = item
    return [merged[name] for name in sorted(merged)]


def find_record(name: str) -> McpRecord | None:
    cleaned = name.strip()
    for item in records():
        if item.name == cleaned:
            return item
    return None


def add_server(
    name: str,
    transport: str,
    command: str = "",
    args: tuple[str, ...] = (),
    cwd: str | None = None,
    url: str = "",
) -> str | None:
    """Store one server. Returns an owner-facing error, or None."""
    cleaned, error = _clean_name(name)
    if error:
        return error
    if find_record(cleaned) is not None:
        return "That MCP server already exists."
    record, error = _build(cleaned, transport, command, args, cwd, url, False)
    if error or record is None:
        return error
    saved = _saved_records()
    saved.append(record)
    _write(saved)
    return None


def update_server(
    name: str,
    *,
    new_name: str = "",
    transport: str = "",
    command: str = "",
    args: tuple[str, ...] | None = None,
    cwd: str = "",
    url: str = "",
) -> str | None:
    """Change one unlocked server. Blank fields keep the current value."""
    current = find_record(name)
    if current is None:
        return "That MCP server is not in the list."
    if current.locked:
        return _LOCKED
    next_name = new_name.strip() or current.name
    if next_name != current.name:
        cleaned, error = _clean_name(next_name)
        if error:
            return error
        if find_record(cleaned) is not None:
            return "That MCP server already exists."
        next_name = cleaned
    record, error = _build(
        next_name,
        transport.strip() or current.transport,
        command.strip() or current.command,
        current.args if args is None else args,
        cwd.strip() or current.cwd,
        url.strip() or current.url,
        False,
    )
    if error or record is None:
        return error
    _replace(current.name, record)
    return None


def remove_server(name: str) -> str | None:
    current = find_record(name)
    if current is None:
        return "That MCP server is not in the list."
    if current.locked:
        return _LOCKED
    _extra.pop(current.name, None)
    saved = [item for item in _saved_records() if item.name != current.name]
    _write(saved)
    return None


def parse_args(raw: str) -> tuple[tuple[str, ...] | None, str | None]:
    """JSON list, or a shell-style split when the text does not start with [."""
    text = raw.strip()
    if not text:
        return (), None
    if text.startswith("["):
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            return None, "Arguments must be a JSON list of strings."
        if not isinstance(payload, list):
            return None, "Arguments must be a JSON list of strings."
        if any(not isinstance(part, str) for part in payload):
            return None, "Arguments must be a JSON list of strings."
        parts = tuple(payload)
    else:
        parts = tuple(shlex.split(text, posix=False))
    if len(parts) > MAX_MCP_ARG_COUNT:
        return None, "Too many arguments."
    if any(len(part) > MAX_MCP_ARG_CHARS for part in parts):
        return None, "One argument is too long."
    return parts, None


def _build(
    name: str,
    transport: str,
    command: str,
    args: tuple[str, ...],
    cwd: str | None,
    url: str,
    locked: bool,
) -> tuple[McpRecord | None, str | None]:
    kind = transport.strip().casefold()
    if kind not in MCP_TRANSPORTS:
        return None, "Transport must be stdio or http."
    if len(command) > MAX_MCP_COMMAND_CHARS:
        return None, "The command is too long."
    if len(url) > MAX_MCP_URL_CHARS:
        return None, "The URL is too long."
    folder = (cwd or "").strip()
    if len(folder) > MAX_MCP_CWD_CHARS:
        return None, "The working directory is too long."
    if kind == MCP_TRANSPORT_STDIO:
        if not command.strip():
            return None, "A stdio server needs a command."
        return (
            McpRecord(name, kind, command.strip(), args, folder or None, "", locked),
            None,
        )
    error = _check_url(url)
    if error:
        return None, error
    return McpRecord(name, kind, "", (), None, url.strip(), locked), None


def _clean_name(name: str) -> tuple[str, str | None]:
    cleaned = name.strip()
    if not cleaned:
        return "", "The server needs a name."
    if len(cleaned) > MAX_MCP_NAME_CHARS:
        return "", "The server name is too long."
    if cleaned == MCP_DESK_NAME:
        return "", "desk is the built-in server. Use the desk MCP switch."
    first = cleaned[0]
    if not first.isascii() or not first.isalpha():
        return "", "The server name must start with a letter."
    for char in cleaned:
        if char.isascii() and (char.isalnum() or char in {"_", "-"}):
            continue
        return "", "Use letters, digits, _ or - in the server name."
    return cleaned, None


def _check_url(url: str) -> str | None:
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").casefold()
    if parsed.scheme not in {"http", "https"} or not host:
        return "The URL must start with http:// or https:// and name a host."
    if host in MCP_FORBIDDEN_BIND_HOSTS:
        return "The server URL must name one host."
    return None


def _saved_records() -> list[McpRecord]:
    path = catalog_path()
    if not path.is_file():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    items = payload.get("servers") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        return []
    found: list[McpRecord] = []
    for item in items:
        record = _record_from_item(item, locked=False)
        if record is not None:
            found.append(record)
    return found


def _env_records() -> list[McpRecord]:
    raw = os.getenv(_ENV_SERVERS, "").strip()
    if not raw:
        return []
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(payload, list):
        return []
    found: list[McpRecord] = []
    for item in payload:
        record = _record_from_item(item, locked=True)
        if record is not None:
            found.append(record)
    return found


def _record_from_item(item: object, *, locked: bool) -> McpRecord | None:
    if not isinstance(item, dict):
        return None
    name, error = _clean_name(str(item.get("name") or ""))
    if error:
        return None
    transport = str(item.get("transport") or MCP_TRANSPORT_STDIO)
    command = str(item.get("command") or "")
    url = str(item.get("url") or "")
    raw_args = item.get("args") or []
    if not isinstance(raw_args, list):
        return None
    if any(not isinstance(part, str) for part in raw_args):
        return None
    cwd = item.get("cwd")
    folder = str(cwd) if isinstance(cwd, str) else ""
    record, build_error = _build(
        name,
        transport,
        command,
        tuple(raw_args),
        folder,
        url,
        locked,
    )
    if build_error or record is None:
        return None
    return record


def _replace(current_name: str, record: McpRecord) -> None:
    if current_name in _extra:
        _extra.pop(current_name, None)
        _extra[record.name] = record
        saved = [item for item in _saved_records() if item.name != current_name]
        if any(item.name == current_name for item in _saved_records()):
            _write(saved)
        return
    saved = [item for item in _saved_records() if item.name != current_name]
    saved.append(record)
    _write(saved)


def _write(items: list[McpRecord]) -> None:
    path = catalog_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "servers": [
            {
                "name": item.name,
                "transport": item.transport,
                "command": item.command,
                "args": list(item.args),
                "cwd": item.cwd or "",
                "url": item.url,
            }
            for item in items
        ]
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")
