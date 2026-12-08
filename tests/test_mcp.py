import asyncio

from agent_project.consts import (
    TOOL_CREATE_FILE,
    TOOL_CREATE_NOTE,
    TOOL_DELETE_FILE,
    TOOL_LIST_NOTES,
    TOOL_LIST_STORE,
    TOOL_READ_CALENDAR,
    TOOL_READ_CLOCK,
    TOOL_READ_FILE,
    TOOL_READ_NOTE,
    TOOL_REMOVE_NOTE,
    TOOL_RENAME_FILE,
    TOOL_SEARCH_STORE,
    TOOL_UPDATE_NOTE,
)
from agent_project.mcp_server import make_mcp_server
from agent_project.mcp_tools import ALL_TOOL_NAMES


def test_mcp_exposes_the_same_domain_tools(store) -> None:
    server = make_mcp_server(store, exposed=ALL_TOOL_NAMES)
    tools = asyncio.run(server.list_tools())
    names = {tool.name for tool in tools}
    assert {
        TOOL_LIST_STORE,
        TOOL_SEARCH_STORE,
        TOOL_READ_FILE,
        TOOL_CREATE_FILE,
        TOOL_RENAME_FILE,
        TOOL_DELETE_FILE,
        TOOL_READ_CLOCK,
        TOOL_READ_CALENDAR,
        TOOL_LIST_NOTES,
        TOOL_READ_NOTE,
        TOOL_CREATE_NOTE,
        TOOL_UPDATE_NOTE,
        TOOL_REMOVE_NOTE,
    } <= names
