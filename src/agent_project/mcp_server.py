"""Local MCP server (JSON-RPC over stdio). Same functions as the agent."""

import asyncio
import json
import socket
from typing import Any

import uvicorn
from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from agent_project.confirm import ConfirmationGate, run_gated
from agent_project.consts import (
    DEFAULT_MOUNT_VIRTUAL,
    MCP_FORBIDDEN_BIND_HOSTS,
    MCP_HTTP_HOST,
    MCP_HTTP_PATH,
    MCP_HTTP_PORT,
    MCP_IPV6_LOOPBACK,
    MCP_LOCALHOST_NAME,
    STATUS_INVALID,
    STATUS_OK,
    TOOL_UPDATE_NOTE,
)
from agent_project.interactive import compile_interactive
from agent_project.interactive_input import detect_input_methods, engine_info
from agent_project.mounts import Store, default_store
from agent_project.note_drawer import (
    create_note,
    list_notes,
    read_note,
    remove_note,
    update_note,
)
from agent_project.settings import load_settings
from agent_project.shell_tool import run_shell
from agent_project.store_tools import list_store, read_file, search_store
from agent_project.time_tools import read_calendar, read_clock
from agent_project.widget_check import format_errors, validate_spec
from agent_project.write_tools import create_file, delete_file, rename_file


def make_mcp_server(
    store: Store | None = None,
    gate: ConfirmationGate | None = None,
    *,
    allow_interactive: bool = False,
) -> MCPServer:
    """Build a stdio MCP server that calls the agent tool functions."""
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
        """Sensitive: delete a mounted file after a real Python grant."""
        return delete_file(mounted, path, confirm).text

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

    server.add_tool(list_store_tool, name="list_store")
    server.add_tool(search_store_tool, name="search_store")
    server.add_tool(read_file_tool, name="read_file")
    server.add_tool(create_file_tool, name="create_file")
    server.add_tool(rename_file_tool, name="rename_file")
    server.add_tool(delete_file_tool, name="delete_file")
    server.add_tool(run_shell_tool, name="run_shell")
    server.add_tool(read_clock_tool, name="read_clock")
    server.add_tool(read_calendar_tool, name="read_calendar")
    server.add_tool(list_notes_tool, name="list_notes")
    server.add_tool(read_note_tool, name="read_note")
    server.add_tool(create_note_tool, name="create_note")
    server.add_tool(update_note_tool, name="update_note")
    server.add_tool(remove_note_tool, name="remove_note")
    server.add_tool(show_widget_tool, name="show_widget")
    if allow_interactive:
        server.add_tool(show_interactive_tool, name="show_interactive")
        server.add_tool(interactive_engine_tool, name="interactive_engine")
    return server


def main() -> None:
    make_mcp_server(allow_interactive=load_settings().allow_interactive).run("stdio")


def main_http() -> None:
    """Serve on loopback and the router IPv4. Never on every interface."""
    asyncio.run(_serve_http())


async def _serve_http() -> None:
    from agent_project.mcp_service import listen_addresses

    addresses = listen_addresses()
    sockets = bind_listeners(addresses, MCP_HTTP_PORT)
    if not sockets:
        raise SystemExit(1)
    app = make_mcp_server(
        allow_interactive=load_settings().allow_interactive
    ).streamable_http_app(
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
