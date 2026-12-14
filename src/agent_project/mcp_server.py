"""Local MCP server (JSON-RPC over stdio). Same functions as the agent."""

import asyncio
import functools
import json
import socket
from collections.abc import Callable, Iterable
from typing import Any

import uvicorn
from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from agent_project.bluetooth.constants import TOOL_BT_LIST_KNOWN
from agent_project.bluetooth.context import BluetoothContext
from agent_project.bluetooth.factory import bluetooth_service
from agent_project.confirm import ConfirmationGate, run_gated
from agent_project.consts import (
    DEFAULT_MOUNT_VIRTUAL,
    MCP_FORBIDDEN_BIND_HOSTS,
    MCP_HTTP_HOST,
    MCP_HTTP_PATH,
    MCP_HTTP_PORT,
    MCP_IPV6_LOOPBACK,
    MCP_LOCALHOST_NAME,
    MCP_NOT_EXPOSED,
    STATUS_DENIED,
    STATUS_INVALID,
    STATUS_OK,
    TOOL_ADD_SHEET,
    TOOL_CREATE_DOCUMENT,
    TOOL_CREATE_SPREADSHEET,
    TOOL_EDIT_DOCUMENT,
    TOOL_EXPORT_PDF,
    TOOL_LIST_PRINTERS,
    TOOL_PREPARE_PRINT,
    TOOL_PRINT_DOCUMENT,
    TOOL_READ_DOCUMENT,
    TOOL_READ_SHEET,
    TOOL_UPDATE_NOTE,
    TOOL_WRITE_CELLS,
)
from agent_project.devices.backends.base import BackendError
from agent_project.devices.constants import LEVEL_ASK, TOOL_LIST_DEVICES
from agent_project.devices.context import DeviceContext
from agent_project.devices.factory import device_hub
from agent_project.interactive import compile_interactive
from agent_project.interactive_input import detect_input_methods, engine_info
from agent_project.mcp_tools import resolve_exposed
from agent_project.mounts import Store, default_store
from agent_project.note_drawer import (
    create_note,
    list_notes,
    read_note,
    remove_note,
    update_note,
)
from agent_project.policy import PolicyState
from agent_project.ports.constants import (
    TOOL_DESCRIBE_PORT_DEVICE,
    TOOL_EJECT_VOLUME,
    TOOL_LIST_DISPLAYS,
    TOOL_LIST_NETWORK,
    TOOL_LIST_PORT_DEVICES,
)
from agent_project.ports.context import PortsContext
from agent_project.ports.factory import ports_backend
from agent_project.printing.constants import LEVEL_ASK as PRINT_LEVEL_ASK
from agent_project.printing.context import PrintContext
from agent_project.printing.spool import print_spool
from agent_project.settings import load_settings
from agent_project.shell_tool import run_shell
from agent_project.store_tools import list_store, read_file, search_store
from agent_project.time_tools import read_calendar, read_clock
from agent_project.tools import execute_tool
from agent_project.widget_check import format_errors, validate_spec
from agent_project.write_tools import (
    create_file,
    delete_file,
    empty_trash,
    list_trash,
    rename_file,
    trash_file,
)


def make_mcp_server(
    store: Store | None = None,
    gate: ConfirmationGate | None = None,
    *,
    allow_interactive: bool = False,
    exposed: Iterable[str] | None = None,
) -> MCPServer:
    """Build an MCP server that calls the agent tool functions.

    Only tools in the whitelist are registered, so the rest are not listed. The
    default whitelist is the read-only preset (`mcp_tools.resolve_exposed`).
    """
    allowed = resolve_exposed(exposed)
    mounted = store or default_store()
    confirm = gate or ConfirmationGate()
    server = MCPServer("desk-assistant")

    def list_store_tool(path: str = DEFAULT_MOUNT_VIRTUAL) -> str:
        """Read-only: list files under a virtual store path such as /data."""
        return list_store(mounted, path).text

    def search_store_tool(query: str) -> str:
        """Read-only: search mounted notes and files by name or text."""
        return search_store(mounted, query).text

    def read_file_tool(path: str) -> str:
        """Read-only: read a text file by virtual path."""
        return read_file(mounted, path).text

    def create_file_tool(path: str, body: str) -> str:
        """Create a new text file at a virtual path if it is missing."""
        return create_file(mounted, path, body).text

    def rename_file_tool(path: str, new_path: str) -> str:
        """Rename a mounted file to another free virtual path."""
        return rename_file(mounted, path, new_path).text

    def delete_file_tool(path: str) -> str:
        """Sensitive: permanently delete a file or folder after a grant."""
        return delete_file(mounted, path, confirm).text

    def list_trash_tool() -> str:
        """Read-only: list files and folders in /trash."""
        return list_trash(mounted).text

    def trash_file_tool(path: str) -> str:
        """Sensitive: move a file or folder to /trash after a grant."""
        return trash_file(mounted, path, confirm).text

    def empty_trash_tool() -> str:
        """Sensitive: permanently empty /trash after a grant."""
        return empty_trash(mounted, confirm).text

    def run_shell_tool(command: str, cwd: str = DEFAULT_MOUNT_VIRTUAL) -> str:
        """Run one allowed program in a mounted folder; others need a grant."""
        return run_shell(mounted, command, cwd, confirm).text

    def read_clock_tool() -> str:
        """Read-only: local date, time, timezone, ISO stamps, unix time."""
        return read_clock().text

    def read_calendar_tool(year: int | None = None, month: int | None = None) -> str:
        """Read-only: month calendar grid. Defaults to the local month."""
        return read_calendar(year, month).text

    def list_notes_tool(kind: str = "") -> str:
        """List notes in the /notes drawer. Optional kind filter."""
        return list_notes(mounted, kind).text

    def read_note_tool(path: str) -> str:
        """Read one /notes drawer note by virtual path."""
        return read_note(mounted, path).text

    def create_note_tool(
        kind: str,
        name: str = "",
        label: str = "",
        body: str = "",
        items: list[str] | None = None,
    ) -> str:
        """Create a /notes drawer note (quick, labeled, datetime, checklist, other)."""
        return create_note(
            mounted,
            kind,
            name=name,
            label=label,
            body=body,
            items=items,
        ).text

    def update_note_tool(
        path: str,
        label: str = "",
        body: str = "",
        items: list[str] | None = None,
    ) -> str:
        """Sensitive: change a /notes drawer note after a real Python grant."""
        return run_gated(
            TOOL_UPDATE_NOTE,
            path,
            confirm,
            lambda: update_note(mounted, path, label=label, body=body, items=items),
        ).text

    def remove_note_tool(path: str) -> str:
        """Sensitive: delete a /notes drawer note after a real Python grant."""
        return remove_note(mounted, path, confirm).text

    def show_widget_tool(title: str, spec: dict[str, Any]) -> str:
        """Validate a declarative widget spec. Returns the spec when accepted."""
        _spec, errors = validate_spec({**spec, "title": title})
        if errors:
            return json.dumps(
                {"status": STATUS_INVALID, "message": format_errors(errors)}
            )
        return json.dumps(
            {
                "status": STATUS_OK,
                "title": title,
                "spec": spec,
                "message": "Widget accepted. Render it natively.",
            }
        )

    def show_interactive_tool(title: str, code: str) -> str:
        """Compile an Agentic interactive widget. Returns engine metadata and code."""
        _widget, error = compile_interactive(code)
        payload = {
            "title": title,
            "code": code,
            **engine_info(),
            "input": detect_input_methods(),
        }
        if error:
            payload["status"] = STATUS_INVALID
            payload["message"] = error
            return json.dumps(payload)
        payload["status"] = STATUS_OK
        payload["message"] = (
            "Interactive compiled. Render it with the Agentic interactive engine."
        )
        return json.dumps(payload)

    def interactive_engine_tool() -> str:
        """Describe the shared interactive engine, backends, and input methods."""
        return json.dumps(engine_info())

    def delegate(name: str, arguments: dict[str, Any]) -> str:
        """Run a shared agent tool; external agents are always at the Ask level."""
        return execute_tool(
            mounted, name, arguments, gate=confirm, policy=_mcp_policy()
        ).text

    def list_devices_tool() -> str:
        """Read-only: list paired desk devices."""
        return delegate(TOOL_LIST_DEVICES, {})

    def list_port_devices_tool() -> str:
        """Read-only: list USB devices, volumes and network adapters."""
        return delegate(TOOL_LIST_PORT_DEVICES, {})

    def describe_port_device_tool(id: str) -> str:
        """Read-only: describe one USB device or volume by id."""
        return delegate(TOOL_DESCRIBE_PORT_DEVICE, {"id": id})

    def list_displays_tool() -> str:
        """Read-only: list displays."""
        return delegate(TOOL_LIST_DISPLAYS, {})

    def list_network_interfaces_tool() -> str:
        """Read-only: list network interfaces and addresses."""
        return delegate(TOOL_LIST_NETWORK, {})

    def eject_volume_tool(id: str) -> str:
        """Eject one external volume. Needs a real Python grant."""
        return delegate(TOOL_EJECT_VOLUME, {"id": id})

    def bt_list_known_tool() -> str:
        """Read-only: merged Bluetooth devices (connected, known, nearby)."""
        return delegate(TOOL_BT_LIST_KNOWN, {})

    def list_printers_tool() -> str:
        """Read-only: list printers."""
        return delegate(TOOL_LIST_PRINTERS, {})

    def prepare_print_tool(
        source: str = "",
        text: str = "",
        printer: str = "",
        copies: int = 1,
        paper: str = "A4",
    ) -> str:
        """Render a file or text to a PDF preview. Prints nothing."""
        arguments: dict[str, Any] = {"copies": copies, "paper": paper}
        for key, value in (("source", source), ("text", text), ("printer", printer)):
            if value:
                arguments[key] = value
        return delegate(TOOL_PREPARE_PRINT, arguments)

    def print_document_tool(print_id: str) -> str:
        """Print a prepared document. Always asks the owner; never silent."""
        return delegate(TOOL_PRINT_DOCUMENT, {"print_id": print_id})

    def read_document_tool(path: str, offset: int = 0) -> str:
        """Read-only: read a .docx as numbered blocks."""
        return delegate(TOOL_READ_DOCUMENT, {"path": path, "offset": offset})

    def read_sheet_tool(
        path: str, sheet: str = "", cell_range: str = "", offset: int = 0
    ) -> str:
        """Read-only: read rows of a .xlsx or .csv file."""
        arguments: dict[str, Any] = {"path": path, "offset": offset}
        for key, value in (("sheet", sheet), ("cell_range", cell_range)):
            if value:
                arguments[key] = value
        return delegate(TOOL_READ_SHEET, arguments)

    def create_document_tool(
        path: str, blocks: list[dict[str, Any]], title: str = ""
    ) -> str:
        """Create a new .docx from blocks. Never replaces a file."""
        arguments: dict[str, Any] = {"path": path, "blocks": blocks}
        if title:
            arguments["title"] = title
        return delegate(TOOL_CREATE_DOCUMENT, arguments)

    def edit_document_tool(path: str, ops: list[dict[str, Any]]) -> str:
        """Change a .docx. Needs an owner grant that MCP cannot give."""
        return delegate(TOOL_EDIT_DOCUMENT, {"path": path, "ops": ops})

    def create_spreadsheet_tool(
        path: str, sheets: list[dict[str, Any]], header: bool = True
    ) -> str:
        """Create a new .xlsx. Never replaces a file."""
        return delegate(
            TOOL_CREATE_SPREADSHEET,
            {"path": path, "sheets": sheets, "header": header},
        )

    def write_cells_tool(
        path: str, sheet: str, start_cell: str, rows: list[list[str]]
    ) -> str:
        """Write cells into a .xlsx. Needs an owner grant that MCP cannot give."""
        return delegate(
            TOOL_WRITE_CELLS,
            {"path": path, "sheet": sheet, "start_cell": start_cell, "rows": rows},
        )

    def add_sheet_tool(path: str, name: str) -> str:
        """Add a sheet to a .xlsx. Needs an owner grant that MCP cannot give."""
        return delegate(TOOL_ADD_SHEET, {"path": path, "name": name})

    def export_pdf_tool(path: str, paper: str = "A4") -> str:
        """Write a PDF next to a document, sheet, markdown or text file."""
        return delegate(TOOL_EXPORT_PDF, {"path": path, "paper": paper})

    handlers = {
        "read_document": read_document_tool,
        "read_sheet": read_sheet_tool,
        "create_document": create_document_tool,
        "edit_document": edit_document_tool,
        "create_spreadsheet": create_spreadsheet_tool,
        "write_cells": write_cells_tool,
        "add_sheet": add_sheet_tool,
        "export_pdf": export_pdf_tool,
        "list_store": list_store_tool,
        "search_store": search_store_tool,
        "read_file": read_file_tool,
        "create_file": create_file_tool,
        "rename_file": rename_file_tool,
        "delete_file": delete_file_tool,
        "list_trash": list_trash_tool,
        "trash_file": trash_file_tool,
        "empty_trash": empty_trash_tool,
        "run_shell": run_shell_tool,
        "read_clock": read_clock_tool,
        "read_calendar": read_calendar_tool,
        "list_notes": list_notes_tool,
        "read_note": read_note_tool,
        "create_note": create_note_tool,
        "update_note": update_note_tool,
        "remove_note": remove_note_tool,
        "show_widget": show_widget_tool,
        "list_devices": list_devices_tool,
        "list_port_devices": list_port_devices_tool,
        "describe_port_device": describe_port_device_tool,
        "list_displays": list_displays_tool,
        "list_network_interfaces": list_network_interfaces_tool,
        "eject_volume": eject_volume_tool,
        "bt_list_known": bt_list_known_tool,
        "list_printers": list_printers_tool,
        "prepare_print": prepare_print_tool,
        "print_document": print_document_tool,
    }
    if allow_interactive:
        handlers["show_interactive"] = show_interactive_tool
        handlers["interactive_engine"] = interactive_engine_tool
    for name, handler in handlers.items():
        if name in allowed:
            server.add_tool(_guarded(name, handler, allowed), name=name)
    return server


def _from_settings() -> dict[str, Any]:
    settings = load_settings()
    return {
        "allow_interactive": settings.allow_interactive,
        "exposed": settings.mcp_exposed_tools,
    }


def _guarded(name: str, handler: Callable[..., str], allowed: frozenset[str]):
    """A second check inside the handler: a non-listed call fails with an error."""

    @functools.wraps(handler)
    def checked(*args: Any, **kwargs: Any) -> str:
        if name not in allowed:
            return json.dumps(
                {"status": STATUS_DENIED, "message": MCP_NOT_EXPOSED.format(tool=name)}
            )
        return handler(*args, **kwargs)

    return checked


def _mcp_policy() -> PolicyState:
    """Contexts for the shared tools. External agents always get the Ask level."""
    devices = None
    try:
        devices = DeviceContext(device_hub(), LEVEL_ASK)
    except BackendError:
        pass
    return PolicyState(
        require_inspect=False,
        devices=devices,
        ports=PortsContext(ports_backend(), LEVEL_ASK),
        bluetooth=BluetoothContext(bluetooth_service(), LEVEL_ASK),
        printing=PrintContext(print_spool(), PRINT_LEVEL_ASK),
    )


def main() -> None:
    make_mcp_server(**_from_settings()).run("stdio")


def main_http() -> None:
    """Serve on loopback and the router IPv4. Never on every interface."""
    asyncio.run(_serve_http())


async def _serve_http() -> None:
    from agent_project.mcp_service import listen_addresses

    addresses = listen_addresses()
    sockets = bind_listeners(addresses, MCP_HTTP_PORT)
    if not sockets:
        raise SystemExit(1)
    app = make_mcp_server(**_from_settings()).streamable_http_app(
        streamable_http_path=MCP_HTTP_PATH,
        transport_security=_security(addresses),
        host=MCP_HTTP_HOST,
    )
    config = uvicorn.Config(
        app,
        host=MCP_HTTP_HOST,
        port=MCP_HTTP_PORT,
        log_level="warning",
    )
    server = uvicorn.Server(config)
    await server.serve(sockets=sockets)


def bind_listeners(hosts: list[str], port: int) -> list[socket.socket]:
    """Bind each allowed address. A forbidden host is skipped, not widened."""
    sockets: list[socket.socket] = []
    chosen = port
    for host in hosts:
        sock = _bind_one(host, chosen)
        if sock is None:
            if host == MCP_HTTP_HOST:
                _close_all(sockets)
                return []
            continue
        if chosen == 0:
            chosen = int(sock.getsockname()[1])
        sockets.append(sock)
    return sockets


def _bind_one(host: str, port: int) -> socket.socket | None:
    if host in MCP_FORBIDDEN_BIND_HOSTS:
        return None
    ipv6 = ":" in host
    family = socket.AF_INET6 if ipv6 else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    try:
        if ipv6:
            sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        sock.bind((host, port))
        sock.listen(socket.SOMAXCONN)
        sock.setblocking(False)
    except OSError:
        sock.close()
        return None
    return sock


def _close_all(sockets: list[socket.socket]) -> None:
    for sock in sockets:
        sock.close()


def _security(addresses: list[str]) -> TransportSecuritySettings:
    hosts = [MCP_HTTP_HOST, MCP_LOCALHOST_NAME, MCP_IPV6_LOOPBACK, *addresses]
    allowed_hosts: list[str] = []
    allowed_origins: list[str] = []
    for host in hosts:
        if host in MCP_FORBIDDEN_BIND_HOSTS or host in allowed_hosts:
            continue
        allowed_hosts.append(host)
        name = f"[{host}]" if ":" in host else host
        allowed_hosts.append(f"{name}:*")
        allowed_origins.append(f"http://{name}:*")
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        allowed_origins=allowed_origins,
    )


if __name__ == "__main__":
    main()
