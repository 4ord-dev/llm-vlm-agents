"""Call configured MCP servers. The model names a server; Python launches it."""

import asyncio
import json

from mcp import Client, StdioServerParameters

from agent_project.consts import (
    MAX_MCP_TOOLS_LISTED,
    MCP_CALL_TIMEOUT_SECONDS,
    MCP_CHECK_TIMEOUT_SECONDS,
    MCP_DESK_NAME,
    MCP_TRANSPORT_HTTP,
    STATUS_ALREADY_EXISTS,
    STATUS_INVALID,
    STATUS_OK,
)
from agent_project.mcp_catalog import (
    McpRecord,
    add_server,
    clear_stdio,
    find_record,
    parse_args,
    records,
    remember_stdio,
    remove_server,
    update_server,
)
from agent_project.mcp_service import desk_endpoint, desk_service
from agent_project.results import ToolObservation, observation


def register_stdio_server(
    name: str,
    command: str,
    args: list[str],
    cwd: str | None = None,
) -> None:
    """Remember a stdio server for this process. Tests and the owner use this."""
    remember_stdio(name, command, args, cwd)


def clear_stdio_servers() -> None:
    clear_stdio()


def list_mcp_servers() -> ToolObservation:
    """Names the agent may call. Desk is listed even when it is off."""
    rows = [
        {
            "name": item.name,
            "transport": item.transport,
            "locked": item.locked,
        }
        for item in records()
    ]
    rows.append(
        {
            "name": MCP_DESK_NAME,
            "transport": MCP_TRANSPORT_HTTP,
            "locked": True,
            "enabled": desk_service().running(),
        }
    )
    return observation(STATUS_OK, "MCP servers.", servers=rows)


def add_mcp_server(
    name: str,
    transport: str,
    command: str = "",
    args_json: str = "[]",
    cwd: str = "",
    url: str = "",
) -> ToolObservation:
    """Save one stdio or http server for later calls."""
    args, error = parse_args(args_json)
    if error or args is None:
        return observation(
            STATUS_INVALID,
            error or "Arguments must be a JSON list of strings.",
        )
    error = add_server(name, transport, command, args, cwd.strip() or None, url)
    if error:
        status = STATUS_ALREADY_EXISTS if "already exists" in error else STATUS_INVALID
        return observation(status, error)
    return observation(STATUS_OK, "MCP server added.", server=name.strip())


def update_mcp_server(
    name: str,
    new_name: str = "",
    transport: str = "",
    command: str = "",
    args_json: str = "",
    cwd: str = "",
    url: str = "",
) -> ToolObservation:
    """Change one unlocked server. Blank fields keep the current value."""
    args: tuple[str, ...] | None = None
    if args_json.strip():
        parsed, error = parse_args(args_json)
        if error or parsed is None:
            return observation(
                STATUS_INVALID,
                error or "Arguments must be a JSON list.",
            )
        args = parsed
    error = update_server(
        name,
        new_name=new_name,
        transport=transport,
        command=command,
        args=args,
        cwd=cwd,
        url=url,
    )
    if error:
        return observation(STATUS_INVALID, error)
    saved_name = new_name.strip() or name.strip()
    return observation(STATUS_OK, "MCP server updated.", server=saved_name)


def remove_mcp_server(name: str) -> ToolObservation:
    error = remove_server(name)
    if error:
        return observation(STATUS_INVALID, error)
    return observation(STATUS_OK, "MCP server removed.", server=name.strip())


def check_mcp_server(name: str) -> ToolObservation:
    """Open the server and list its tools. Failure means it is down or missing."""
    report = probe_mcp_server(name)
    status = STATUS_OK if report["up"] else STATUS_INVALID
    return observation(
        status,
        str(report["message"]),
        server=name.strip(),
        up=report["up"],
        tools=report["tools"],
    )


def probe_mcp_server(name: str) -> dict[str, object]:
    """Short reachability report for the agent and the Settings check."""
    cleaned = name.strip()
    if cleaned == MCP_DESK_NAME and not desk_service().running():
        return {"up": False, "message": "The desk MCP server is off.", "tools": []}
    tools, error = asyncio.run(_list_tools(cleaned, MCP_CHECK_TIMEOUT_SECONDS))
    if error:
        return {"up": False, "message": error, "tools": []}
    names = [item["name"] for item in tools]
    return {"up": True, "message": f"{cleaned} is up.", "tools": names}


def list_mcp_tools(server: str) -> ToolObservation:
    tools, error = asyncio.run(_list_tools(server.strip()))
    if error:
        return observation(STATUS_INVALID, error)
    shown = tools[:MAX_MCP_TOOLS_LISTED]
    return observation(STATUS_OK, "MCP tools.", server=server.strip(), tools=shown)


def call_mcp_tool(server: str, tool: str, arguments_json: str) -> ToolObservation:
    try:
        arguments = json.loads(arguments_json or "{}")
    except json.JSONDecodeError:
        return observation(STATUS_INVALID, "arguments_json must be a JSON object.")
    if not isinstance(arguments, dict):
        return observation(STATUS_INVALID, "arguments_json must be a JSON object.")
    text, error = asyncio.run(_call(server.strip(), tool.strip(), arguments))
    if error:
        return observation(STATUS_INVALID, error)
    return observation(
        STATUS_OK,
        text or "The tool returned no text.",
        server=server.strip(),
        tool=tool.strip(),
    )


async def _open(server: str, timeout: float):
    if server == MCP_DESK_NAME:
        if not desk_service().running():
            raise ConnectionError("The desk MCP server is off.")
        return Client(desk_endpoint(), read_timeout_seconds=timeout)
    target = find_record(server)
    if target is None:
        raise ConnectionError(f"No MCP server named {server}.")
    return _client_for(target, timeout)


def _client_for(target: McpRecord, timeout: float) -> Client:
    if target.transport == MCP_TRANSPORT_HTTP:
        return Client(target.url, read_timeout_seconds=timeout)
    params = StdioServerParameters(
        command=target.command,
        args=list(target.args),
        cwd=target.cwd,
    )
    return Client(params, read_timeout_seconds=timeout)


async def _list_tools(
    server: str, timeout: float = MCP_CALL_TIMEOUT_SECONDS
) -> tuple[list[dict[str, str]], str | None]:
    try:
        client = await _open(server, timeout)
    except ConnectionError as error:
        return [], str(error)
    try:
        async with client as opened:
            listed = await opened.list_tools()
    except Exception:
        return [], f"Could not list tools on {server}."
    tools = []
    for tool in listed.tools:
        tools.append(
            {
                "name": tool.name,
                "description": (tool.description or "").strip(),
            }
        )
    return tools, None


async def _call(
    server: str, tool: str, arguments: dict[str, object]
) -> tuple[str, str | None]:
    try:
        client = await _open(server, MCP_CALL_TIMEOUT_SECONDS)
    except ConnectionError as error:
        return "", str(error)
    try:
        async with client as opened:
            result = await opened.call_tool(tool, arguments)
    except Exception:
        return "", f"Could not call {tool} on {server}."
    if result.is_error:
        return "", _result_text(result) or f"{tool} on {server} failed."
    return _result_text(result), None


def _result_text(result: object) -> str:
    parts: list[str] = []
    for block in getattr(result, "content", None) or []:
        text = getattr(block, "text", None)
        if isinstance(text, str) and text:
            parts.append(text)
    if parts:
        return "\n".join(parts)
    structured = getattr(result, "structured_content", None)
    if structured is not None:
        return json.dumps(structured, ensure_ascii=False)
    return ""
